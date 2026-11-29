# Dosya: engine/admission_estimator.py
from dataclasses import dataclass
from pathlib import Path
import re

from config import DB_PATH
from data.yks_catalog import YksCatalog
from db.database import get_connection
from engine.yks_score_calculator import get_avg_yks_scores_for_exam_type


@dataclass(frozen=True)
class CategoryBestMatch:
  category_name: str
  matched_title: str
  matched_score: float | None
  gap_or_margin: float | None


CATEGORIES: tuple[str, ...] = (
    "Bilgisayar",
    "Elektrik / Mekanik",
    "Tıp Alanındakiler",
    "Vakıf",
    "Devlet",
)

_COMPUTER_RE = re.compile(
    r"\b(bilgisayar|yazılım|yazilim|yapay\s*zeka|bilişim|bilisim|veri\s*bilimi|siber)\b",
    re.IGNORECASE,
)

_ELEC_MECH_RE = re.compile(
    r"\b(elektrik|elektronik|mekanik|makine|mekatronik|otomotiv|enerji|kontrol\s*ve\s*otomasyon|haberleşme|haberlesme|uçak|uzay|havacılık|havacilik)\b",
    re.IGNORECASE,
)

_MEDICAL_RE = re.compile(
    r"\b(tıp|tip|diş\s*hekimliği|dis\s*hekimligi|eczacılık|eczacilik)\b",
    re.IGNORECASE,
)


def _extract_program_fields(prog) -> tuple[str, str, str, float]:
  """Farklı katalog şemalarına dayanıklı şekilde (uni, bolum, tur_veya_etiket, puan) döner."""
  if isinstance(prog, dict):
    uni = str(
        prog.get("universite_adi")
        or prog.get("university")
        or prog.get("uni")
        or ""
    ).strip()
    bolum = str(
        prog.get("bolum")
        or prog.get("program_adi")
        or prog.get("department")
        or ""
    ).strip()
    label = str(
        prog.get("uni_bolum_label") or f"{uni} - {bolum}".strip(" -")
    ).strip()
    uni_type = str(
        prog.get("universite_turu")
        or prog.get("kurum_turu")
        or prog.get("tur")
        or ""
    ).strip()
    raw_score = (
        prog.get("en_kucuk_puan")
        if prog.get("en_kucuk_puan") is not None
        else (prog.get("min_puan") or prog.get("puan") or 0.0)
    )
  else:
    uni = str(
        getattr(prog, "universite_adi", "")
        or getattr(prog, "university", "")
        or ""
    ).strip()
    bolum = str(
        getattr(prog, "bolum", "")
        or getattr(prog, "program_adi", "")
        or getattr(prog, "department", "")
        or ""
    ).strip()
    label = str(
        getattr(prog, "uni_bolum_label", "") or f"{uni} - {bolum}".strip(" -")
    ).strip()
    uni_type = str(
        getattr(prog, "universite_turu", "")
        or getattr(prog, "kurum_turu", "")
        or getattr(prog, "tur", "")
        or ""
    ).strip()
    raw_score = getattr(prog, "en_kucuk_puan", None)
    if raw_score is None:
      raw_score = getattr(
          prog, "min_puan", getattr(prog, "puan", 0.0)
      )

  try:
    score = float(raw_score or 0.0)
  except (TypeError, ValueError):
    score = 0.0

  combined_meta = f"{uni} {uni_type} {label}".strip()
  return uni, bolum, combined_meta, score


def _is_foundation_uni(combined_meta: str) -> bool:
  lowered = combined_meta.lower()
  return ("vakıf" in lowered) or ("vakif" in lowered)


def _matches_category(category: str, bolum: str, combined_meta: str) -> bool:
  dept_text = f"{bolum} {combined_meta}"
  if category == "Bilgisayar":
    return bool(_COMPUTER_RE.search(dept_text))
  if category == "Elektrik / Mekanik":
    return bool(_ELEC_MECH_RE.search(dept_text))
  if category == "Tıp Alanındakiler":
    return bool(_MEDICAL_RE.search(dept_text))
  if category == "Vakıf":
    return _is_foundation_uni(combined_meta)
  if category == "Devlet":
    return not _is_foundation_uni(combined_meta)
  return False


def _iter_catalog_programs(catalog_path: str = "data/yks_data.json"):
  cat = YksCatalog(catalog_path)
  for attr in ("programs", "items", "records", "data", "_programs"):
    val = getattr(cat, attr, None)
    if isinstance(val, (list, tuple)) and val:
      return list(val)
  # Arama metodu boş sorguyla tüm kayıtları dönüyorsa kullan
  if hasattr(cat, "search"):
    try:
      res = cat.search("", limit=50000)
      if res:
        return list(res)
    except TypeError:
      pass
  return []


def get_estimated_user_score(db_path: Path = DB_PATH) -> float:
  """Kullanıcının AYT/TYT ortalama puanından güncel tahmini puanı üretir."""
  ayt_avg5, _ = get_avg_yks_scores_for_exam_type("AYT", db_path=db_path)
  tyt_avg5, _ = get_avg_yks_scores_for_exam_type("TYT", db_path=db_path)
  # AYT denemesi varsa AYT puanını, yoksa TYT puanını temel alır
  return round(ayt_avg5 if ayt_avg5 > 0 else tyt_avg5, 2)


def find_best_admissible_by_category(
    user_score: float | None = None,
    catalog_path: str = "data/yks_data.json",
    db_path: Path = DB_PATH,
) -> list[CategoryBestMatch]:
  """
    5 kategorinin her birinde, kullanıcının puanıyla (user_score) girebileceği
    en yüksek taban puanlı programı bulur.
    """
  score_limit = (
      float(user_score)
      if user_score is not None
      else get_estimated_user_score(db_path=db_path)
  )
  programs = _iter_catalog_programs(catalog_path=catalog_path)

  results: list[CategoryBestMatch] = []

  for cat in CATEGORIES:
    eligible: list[tuple[float, str]] = []
    for prog in programs:
      uni, bolum, meta, prog_score = _extract_program_fields(prog)
      if prog_score <= 0:
        continue
      if not _matches_category(cat, bolum, meta):
        continue
      if prog_score <= score_limit:
        display_name = (
            f"{uni} — {bolum}".strip(" —") if (uni or bolum) else meta
        )
        eligible.append((prog_score, display_name))

    if not eligible:
      results.append(
          CategoryBestMatch(
              category_name=cat,
              matched_title="Henüz bu puanla girilebilen program yok",
              matched_score=None,
              gap_or_margin=None,
          )
      )
      continue

    # Girebildiği programlar arasında taban puanı EN YÜKSEK olanı seç
    best_score, best_title = max(eligible, key=lambda item: item[0])
    margin = round(score_limit - best_score, 2)
    results.append(
        CategoryBestMatch(
            category_name=cat,
            matched_title=best_title,
            matched_score=round(best_score, 2),
            gap_or_margin=margin,
        )
    )

  return results

def ensure_custom_queries_table(conn) -> None:
  conn.execute("""
        CREATE TABLE IF NOT EXISTS custom_target_queries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query_text TEXT NOT NULL UNIQUE
        )
        """)
  conn.commit()


def add_custom_query(query_text: str, db_path: Path = DB_PATH) -> None:
  cleaned = " ".join((query_text or "").strip().split())
  if not cleaned:
    return
  with get_connection(db_path) as conn:
    ensure_custom_queries_table(conn)
    conn.execute(
        "INSERT OR IGNORE INTO custom_target_queries (query_text) VALUES (?)",
        (cleaned,),
    )
    conn.commit()


def delete_custom_query(query_id: int, db_path: Path = DB_PATH) -> None:
  with get_connection(db_path) as conn:
    ensure_custom_queries_table(conn)
    conn.execute("DELETE FROM custom_target_queries WHERE id = ?", (query_id,))
    conn.commit()


def get_custom_queries(db_path: Path = DB_PATH) -> list[tuple[int, str]]:
  with get_connection(db_path) as conn:
    ensure_custom_queries_table(conn)
    rows = conn.execute(
        "SELECT id, query_text FROM custom_target_queries ORDER BY id ASC"
    ).fetchall()
  return [(int(r[0]), str(r[1])) for r in rows]


def find_best_for_custom_queries(
    user_score: float | None = None,
    catalog_path: str = "data/yks_data.json",
    db_path: Path = DB_PATH,
) -> list[dict]:
  """
    Kullanıcının eklediği her özel bölüm/arama kelimesi için girebileceği
    en yüksek taban puanlı programı döner.
    """
  score_limit = (
      float(user_score)
      if user_score is not None
      else get_estimated_user_score(db_path=db_path)
  )
  queries = get_custom_queries(db_path=db_path)
  if not queries:
    return []

  programs = _iter_catalog_programs(catalog_path=catalog_path)
  parsed_programs: list[tuple[float, str, str]] = []
  for prog in programs:
    uni, bolum, meta, prog_score = _extract_program_fields(prog)
    if prog_score <= 0:
      continue
    display_name = f"{uni} — {bolum}".strip(" —") if (uni or bolum) else meta
    search_haystack = f"{bolum} {meta}".lower()
    parsed_programs.append((prog_score, display_name, search_haystack))

  out: list[dict] = []
  for q_id, q_text in queries:
    needle = q_text.lower()
    eligible = [
        (p_score, title)
        for p_score, title, haystack in parsed_programs
        if needle in haystack and p_score <= score_limit
    ]
    if eligible:
      best_score, best_title = max(eligible, key=lambda x: x[0])
      out.append({
          "id": q_id,
          "query_text": q_text,
          "matched_title": best_title,
          "matched_score": round(best_score, 2),
      })
    else:
      out.append({
          "id": q_id,
          "query_text": q_text,
          "matched_title": "Bu puanla eşleşen program yok",
          "matched_score": None,
      })
  return out