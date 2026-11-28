# Dosya: db/repositories/target_repository.py
from datetime import datetime
from pathlib import Path
from db.database import get_connection
from data.yks_catalog import YksCatalog, YksProgram


def save_target_program(
    program: YksProgram,
    exam_type: str = "TYT",
    db_path: Path | None = None,
) -> None:
  """Seçilen üniversite-bölüm programını targets tablosuna kaydeder (aynısı varsa günceller)."""
  normalized_exam = exam_type if exam_type in ("TYT", "AYT") else "TYT"
  now_iso = datetime.now().isoformat(timespec="seconds")

  with get_connection(db_path) as conn:
    existing = conn.execute(
        "SELECT id FROM targets WHERE program_name = ?",
        (program.uni_bolum_label,),
    ).fetchone()

    if existing:
      conn.execute(
          """
                UPDATE targets
                SET exam_type = ?,
                    target_rank = ?,
                    target_net = ?,
                    source = ?,
                    updated_at = ?
                WHERE id = ?
                """,
          (
              normalized_exam,
              program.sira or None,
              program.en_kucuk_puan,
              f"catalog:{program.program_kodu}",
              now_iso,
              int(existing[0]),
          ),
      )
    else:
      conn.execute(
          """
                INSERT INTO targets (
                    exam_type, program_name, target_rank, target_net, source, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
          (
              normalized_exam,
              program.uni_bolum_label,
              program.sira or None,
              program.en_kucuk_puan,
              f"catalog:{program.program_kodu}",
              now_iso,
          ),
      )
    conn.commit()


def delete_target_program(
    program: YksProgram, db_path: Path | None = None
) -> None:
  """Seçilen üniversite-bölüm kaydını targets tablosundan siler."""
  with get_connection(db_path) as conn:
    conn.execute(
        "DELETE FROM targets WHERE program_name = ? OR source = ?",
        (program.uni_bolum_label, f"catalog:{program.program_kodu}"),
    )
    conn.commit()


def load_saved_target_programs(
    catalog: YksCatalog, db_path: Path | None = None
) -> list[YksProgram]:
  """
    targets tablosundaki kayıtları okur ve mümkünse katalogdaki tam YksProgram
    nesnesiyle eşleştirir; katalogda yoksa temel alanlarla YksProgram üretir.
    """
  by_code = {p.program_kodu: p for p in catalog.programs}
  by_label = {p.uni_bolum_label: p for p in catalog.programs}

  with get_connection(db_path) as conn:
    rows = conn.execute(
        """
            SELECT program_name, target_rank, target_net, source
            FROM targets
            ORDER BY id ASC
            """
    ).fetchall()

  restored: list[YksProgram] = []
  for program_name, target_rank, target_net, source in rows:
    matched: YksProgram | None = None

    if source and str(source).startswith("catalog:"):
      code_str = str(source).split(":", 1)[1].strip()
      if code_str.isdigit():
        matched = by_code.get(int(code_str))

    if matched is None:
      matched = by_label.get(str(program_name))

    if matched is not None:
      restored.append(matched)
    else:
      # Katalogta bulunamayan eski kayıtlar için yedek YksProgram satırı
      parts = str(program_name).split(" - ", 1)
      uni_name = parts[0].strip()
      bolum_name = parts[1].strip() if len(parts) > 1 else str(program_name)
      restored.append(
          YksProgram(
              sira=int(target_rank or 0),
              program_kodu=0,
              universite_turu="",
              universite_adi=uni_name,
              fakulte="",
              bolum=bolum_name,
              genel_kontenjan=0,
              yerlesen=0,
              en_kucuk_puan=float(target_net or 0.0),
              avg_puan=float(target_net or 0.0),
              en_buyuk_puan=float(target_net or 0.0),
          )
      )

  return restored