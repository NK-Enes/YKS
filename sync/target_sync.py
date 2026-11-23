from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from config import DB_PATH
from db.database import get_connection


def _validate_target_payload(items: Any) -> list[dict[str, Any]]:
    """
    Dış kaynaktan gelen JSON listesinin beklenen şemaya uyduğunu doğrular:
    Her öğe 'exam_type' ('TYT'|'AYT'), 'program_name' (str) ve 'target_net' (sayı) içermeli;
    opsiyonel 'target_rank' (int veya None) bulunabilir.
    """
    if not isinstance(items, list):
        raise ValueError("Hedef listesi bir JSON dizisi (list) olmalıdır.")

    validated: list[dict[str, Any]] = []
    for entry in items:
        if not isinstance(entry, dict):
            raise ValueError("Her hedef kaydı bir nesne (dict) olmalıdır.")

        exam_type = entry.get("exam_type")
        program_name = entry.get("program_name")
        target_net = entry.get("target_net")
        target_rank = entry.get("target_rank")

        if exam_type not in ("TYT", "AYT"):
            raise ValueError(f"Geçersiz exam_type: {exam_type}")
        if not isinstance(program_name, str) or not program_name.strip():
            raise ValueError("Geçersiz program_name.")
        if not isinstance(target_net, (int, float)) or isinstance(target_net, bool) or target_net < 0:
            raise ValueError("Geçersiz target_net.")
        if target_rank is not None and (
            not isinstance(target_rank, int) or isinstance(target_rank, bool) or target_rank <= 0
        ):
            raise ValueError("Geçersiz target_rank.")

        validated.append(
            {
                "exam_type": exam_type,
                "program_name": program_name.strip(),
                "target_net": float(target_net),
                "target_rank": target_rank,
            }
        )

    return validated


def sync_targets_from_url(
    url: str,
    timeout_seconds: float = 5.0,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """
    Opsiyonel senkronizasyon modülü:
    Uzak JSON kaynağından hedef listesini çeker, doğrular ve yerel veritabanına yazar.
    İnternet yoksa, zaman aşımı olursa veya veri bozuksa hata fırlatmadan
    mevcut yerel verileri korur.
    """
    try:
        req = Request(url, headers={"User-Agent": "YKS-Hunter-System/1.1"})
        with urlopen(req, timeout=timeout_seconds) as resp:
            raw_text = resp.read().decode("utf-8")
        payload = json.loads(raw_text)
        records = _validate_target_payload(payload)
    except Exception as exc:
        return {
            "synced": False,
            "imported_count": 0,
            "error": str(exc),
            "message": "Çevrimdışı veya kaynak erişilemez; mevcut yerel hedefler korundu.",
        }

    now_iso = datetime.now(timezone.utc).isoformat()
    imported = 0

    try:
        with get_connection(db_path) as conn:
            # Sadece uzak senkron kayıtlarını tazeleyip yerel manuel hedefleri koru
            conn.execute("DELETE FROM targets WHERE source = 'remote_sync';")
            for item in records:
                conn.execute(
                    """
                    INSERT INTO targets (
                        exam_type,
                        program_name,
                        target_rank,
                        target_net,
                        source,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, 'remote_sync', ?);
                    """,
                    (
                        item["exam_type"],
                        item["program_name"],
                        item["target_rank"],
                        item["target_net"],
                        now_iso,
                    ),
                )
                imported += 1
    except Exception as exc:
        return {
            "synced": False,
            "imported_count": 0,
            "error": str(exc),
            "message": "Yerel veritabanına yazılırken hata oluştu; mevcut veriler korundu.",
        }

    return {
        "synced": True,
        "imported_count": imported,
        "error": None,
        "message": f"{imported} hedef kaydı senkronize edildi.",
    }