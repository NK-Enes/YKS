# Dosya: yks_catalog.py
from dataclasses import dataclass
import json
from pathlib import Path


def normalize_tr(text: str) -> str:
  """Türkçe karakterleri güvenli şekilde küçük harfe çevirir."""
  tr_map = str.maketrans({
      "İ": "i",
      "I": "ı",
      "Ğ": "ğ",
      "Ü": "ü",
      "Ş": "ş",
      "Ö": "ö",
      "Ç": "ç",
  })
  return text.translate(tr_map).lower().strip()


@dataclass(frozen=True)
class YksProgram:
  sira: int
  program_kodu: int
  universite_turu: str
  universite_adi: str
  fakulte: str
  bolum: str
  genel_kontenjan: int
  yerlesen: int
  en_kucuk_puan: float
  avg_puan: float
  en_buyuk_puan: float

  @property
  def uni_bolum_label(self) -> str:
    return f"{self.universite_adi} - {self.bolum}"


class YksCatalog:

  def __init__(self, json_path: str | Path = "data/yks_data.json") -> None:
    self.json_path = Path(json_path)
    self.programs: list[YksProgram] = []
    self.load()

  def load(self) -> None:
    if not self.json_path.exists():
      self.programs = []
      return

    with self.json_path.open("r", encoding="utf-8-sig") as f:
      raw = json.load(f)

    items = raw if isinstance(raw, list) else raw.get("programs", [])
    parsed: list[YksProgram] = []

    for item in items:
      try:
        parsed.append(
            YksProgram(
                sira=int(item.get("Sıra", 0) or 0),
                program_kodu=int(item["Program Kodu"]),
                universite_turu=str(item.get("Üniversite Türü", "")).strip(),
                universite_adi=str(item.get("Üniversite Adı", "")).strip(),
                fakulte=str(item.get("Fakülte", "")).strip(),
                bolum=str(item.get("Bölüm", "")).strip(),
                genel_kontenjan=int(item.get("Genel Kontenjan", 0) or 0),
                yerlesen=int(item.get("Yerleşen", 0) or 0),
                en_kucuk_puan=float(item.get("En Küçük Puan", 0.0) or 0.0),
                avg_puan=float(item.get("Avg Puan", 0.0) or 0.0),
                en_buyuk_puan=float(item.get("En Büyük Puan", 0.0) or 0.0),
            )
        )
      except (KeyError, TypeError, ValueError):
        continue

    self.programs = parsed

  def search(self, query: str, limit: int = 20) -> list[YksProgram]:
    q = normalize_tr(query)
    if not q:
      return self.programs[:limit]

    tokens = q.split()
    results: list[YksProgram] = []

    for prog in self.programs:
      searchable = normalize_tr(
          f"{prog.universite_adi} {prog.bolum} {prog.fakulte}"
      )
      if all(tok in searchable for tok in tokens):
        results.append(prog)
        if len(results) >= limit:
          break

    return results