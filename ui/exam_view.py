# Dosya: ui/exam_view.py
from datetime import date
import sqlite3
import customtkinter as ctk

from config import DB_PATH
from db.repositories.practice_repository import (
    get_practice_progress,
    get_topics_by_subject,
    save_practice_session,
    save_review_item,
)
from engine.hunter_xp_engine import record_xp_event
from engine.review_flow import (
    ReviewStep,
    build_multi_subject_review_steps,
    calculate_session_stats,
)
from themes.theme import (
    ACCENT_BLUE,
    BORDER_DARK,
    CARD_DARK,
    PANEL_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

EXAM_TYPES = ["TYT", "AYT", "BRANS", "TEST"]

TYT_SUBJECTS = ["Türkçe", "TYT-Tarih", "TYT-Coğrafya", "TYT-Felsefe", "TYT-Din Kültürü", "TYT-Matematik", "TYT-Fizik", "TYT-Kimya", "TYT-Biyoloji"]
AYT_SUBJECTS = ["AYT Matematik", "AYT-Fizik", "AYT-Kimya", "AYT-Biyoloji"]
_SUBJECT_CANDIDATES: dict[str, list[str]] = {
    "TYT-Türkçe": ["Türkçe", "TYT Türkçe", "TYT-Türkçe"],
    "TYT-Tarih": ["Tarih", "TYT Tarih", "TYT-Tarih", "History"],
    "TYT-Coğrafya": ["Coğrafya", "TYT Coğrafya", "TYT-Coğrafya", "Geography"],
    "TYT-Felsefe": ["Felsefe", "TYT Felsefe", "TYT-Felsefe", "Philosophy"],
    "TYT-Din Kültürü": ["Din Kültürü", "Din Kültürü ve Ahlak Bilgisi", "TYT Din", "Religion"],
    "TYT-Matematik": ["Matematik", "TYT Matematik", "TYT-Matematik"],
    "TYT-Fizik": ["Fizik", "TYT Fizik", "TYT-Fizik", "Physics"],
    "TYT-Kimya": ["Kimya", "TYT Kimya", "TYT-Kimya", "Chemistry"],
    "TYT-Biyoloji": ["Biyoloji", "TYT Biyoloji", "TYT-Biyoloji", "Biology"],
    "AYT Matematik": ["AYT Matematik", "Mathematic", "AYT-Matematik"],
    "AYT-Fizik": ["AYT Fizik", "Fizik", "AYT-Fizik", "Physics"],
    "AYT-Kimya": ["AYT Kimya", "Kimya", "AYT-Kimya", "Chemistry"],
    "AYT-Biyoloji": ["AYT Biyoloji", "Biyoloji", "AYT-Biyoloji", "Biology"],
    "Sosyal": ["Sosyal", "Tarih", "Coğrafya", "Felsefe", "Din Kültürü"],
    "Fen": ["Fen", "Fizik", "Kimya", "Biyoloji"],
    "Matematik": ["Matematik", "TYT Matematik", "AYT Matematik"],
    "Fizik": ["Fizik", "TYT Fizik", "AYT Fizik"],
    "Kimya": ["Kimya", "TYT Kimya", "AYT Kimya"],
    "Biyoloji": ["Biyoloji", "TYT Biyoloji", "AYT Biyoloji"],
    "Edebiyat": ["Edebiyat", "Türk Dili ve Edebiyatı"],
    "Tarih": ["Tarih", "TYT Tarih", "AYT Tarih"],
    "Coğrafya": ["Coğrafya", "TYT Coğrafya", "AYT Coğrafya"],
}
PRACTICE_SUBJECTS = [
    "TYT-Türkçe",
    "TYT-Tarih",
    "TYT-Coğrafya",
    "TYT-Felsefe",
    "TYT-Din Kültürü",
    "TYT-Matematik",
    "TYT-Fizik",
    "TYT-Kimya",
    "TYT-Biyoloji",
    "AYT Matematik",
    "AYT-Fizik",
    "AYT-Kimya",
    "AYT-Biyoloji",
]

ERROR_REASONS = [
    "konu_eksigi",
    "sure_yetmedi",
    "dikkat_hatasi",
    "supheli_dogru",
]

def _subject_search_candidates(subject: str) -> list[str]:
  cleaned = (subject or "").strip()
  if not cleaned:
    return []
  if cleaned in _SUBJECT_CANDIDATES:
    return _SUBJECT_CANDIDATES[cleaned]

  # "TYT-Tarih" veya "AYT-Biyoloji" gibi kalıpları otomatik parçala
  candidates: list[str] = [cleaned]
  for prefix in ("TYT-", "AYT-", "TYT ", "AYT "):
    if cleaned.upper().startswith(prefix):
      base = cleaned[len(prefix) :].strip()
      if base and base not in candidates:
        candidates.append(base)
  return candidates

class ExamView(ctk.CTkFrame):
    def __init__(self, master, app=None, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app = app
        self.today_str = getattr(app, "today_str", None) or date.today().isoformat()

        self._active_ref_type: str = "PRACTICE"
        self._active_ref_id: int = 0
        self._review_steps: list[ReviewStep] = []
        self._current_step_idx: int = 0
        self._topic_options_map: dict[str, str] = {}
        self._dyb_entries: dict[str, tuple[ctk.CTkEntry, ctk.CTkEntry, ctk.CTkEntry]] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_stage1_left()
        self._build_stage2_right()

        self._on_type_or_subject_changed()
        self._refresh_step_ui()

    def _build_header(self) -> None:
        lbl = ctk.CTkLabel(
            self,
            text="DENEME & BRANŞ / TEST KAYDI — 2 AŞAMALI ANALİZ",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        lbl.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(14, 8))

    def _active_exam_type_filter(self) -> str | None:
        active_mode = getattr(self, "_active_session_mode", None) or self.type_menu.get()
        if active_mode in ("TYT", "AYT"):
            return active_mode

        subj = (self.subject_menu.get() or "").strip().upper()
        if subj.startswith("AYT"):
            return "AYT"
        if subj.startswith("TYT"):
            return "TYT"
        return None

    def _build_stage1_left(self) -> None:
        left = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        left.grid(row=1, column=0, sticky="nsew", padx=(20, 10), pady=(0, 16))
        left.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            left,
            text="1. Aşama: Deneme / Branş / Test Girişi",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=ACCENT_BLUE,
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 8))

        ctk.CTkLabel(left, text="Tür:", text_color=TEXT_SECONDARY).grid(
            row=1, column=0, sticky="w", padx=14, pady=3
        )
        self.type_menu = ctk.CTkOptionMenu(
            left,
            values=EXAM_TYPES,
            command=lambda _v: self._on_type_or_subject_changed(),
        )
        self.type_menu.grid(row=1, column=1, sticky="ew", padx=14, pady=3)
        self.type_menu.set("TYT")

        self.subject_lbl = ctk.CTkLabel(left, text="Ders:", text_color=TEXT_SECONDARY)
        self.subject_lbl.grid(row=2, column=0, sticky="w", padx=14, pady=3)
        self.subject_menu = ctk.CTkOptionMenu(
            left,
            values=PRACTICE_SUBJECTS,
            command=lambda _v: self._on_type_or_subject_changed(),
        )
        self.subject_menu.grid(row=2, column=1, sticky="ew", padx=14, pady=3)
        self.subject_menu.set("TYT-Türkçe")

        ctk.CTkLabel(left, text="Başlık:", text_color=TEXT_SECONDARY).grid(
            row=3, column=0, sticky="w", padx=14, pady=3
        )
        self.title_entry = ctk.CTkEntry(left, placeholder_text="Örn: 3D Deneme / Branş")
        self.title_entry.grid(row=3, column=1, sticky="ew", padx=14, pady=3)

        ctk.CTkLabel(left, text="Tarih:", text_color=TEXT_SECONDARY).grid(
            row=4, column=0, sticky="w", padx=14, pady=3
        )
        self.date_entry = ctk.CTkEntry(left)
        self.date_entry.grid(row=4, column=1, sticky="ew", padx=14, pady=3)
        self.date_entry.insert(0, self.today_str)

        # TYT / AYT için ders bazlı D/Y/B, BRANS / TEST için tek satır D/Y/B konteyneri
        self.dyb_frame = ctk.CTkFrame(left, fg_color="transparent")
        self.dyb_frame.grid(row=5, column=0, columnspan=2, sticky="ew", padx=14, pady=(8, 4))
        self.dyb_frame.grid_columnconfigure(0, weight=2)
        self.dyb_frame.grid_columnconfigure((1, 2, 3), weight=1)

        self.stats_lbl = ctk.CTkLabel(
            left,
            text="Toplam Net: 0.00 | Başarı: %0.00",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        self.stats_lbl.grid(row=6, column=0, columnspan=2, sticky="w", padx=14, pady=(4, 6))

        btn_row = ctk.CTkFrame(left, fg_color="transparent")
        btn_row.grid(row=7, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 8))
        btn_row.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            btn_row,
            text="Net Hesapla",
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            command=self._recalculate_preview,
        ).grid(row=0, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            btn_row,
            text="Kaydet ve 2. Aşamayı Başlat",
            fg_color=ACCENT_BLUE,
            command=self._on_save_stage1,
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        self.progress_box = ctk.CTkTextbox(left, height=120, fg_color=PANEL_DARK)
        self.progress_box.grid(row=8, column=0, columnspan=2, sticky="nsew", padx=14, pady=(0, 14))
        self.progress_box.configure(state="disabled")

    def _build_stage2_right(self) -> None:
        right = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        right.grid(row=1, column=1, sticky="nsew", padx=(10, 20), pady=(0, 16))
        right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            right,
            text="2. Aşama: Sıralı Yanlış / Boş Konu & Hata Nedeni",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=ACCENT_BLUE,
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 6))

        self.step_status_lbl = ctk.CTkLabel(
            right,
            text="Bekleyen Yanlış veya Boş adımı yok.",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.step_status_lbl.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))

        self.topic_filter_entry = ctk.CTkEntry(
            right,
            placeholder_text="Aktif dersin konularında ara...",
        )
        self.topic_filter_entry.grid(row=2, column=0, sticky="ew", padx=14, pady=4)
        self.topic_filter_entry.bind("<KeyRelease>", lambda _e: self._reload_topics_for_subject())

        self.topic_menu = ctk.CTkOptionMenu(right, values=["Konu seçilmedi"])
        self.topic_menu.grid(row=3, column=0, sticky="ew", padx=14, pady=4)

        ctk.CTkLabel(right, text="Hata Nedeni:", text_color=TEXT_SECONDARY, anchor="w").grid(
            row=4, column=0, sticky="w", padx=14, pady=(8, 2)
        )
        self.reason_menu = ctk.CTkOptionMenu(right, values=ERROR_REASONS)
        self.reason_menu.grid(row=5, column=0, sticky="ew", padx=14, pady=4)
        self.reason_menu.set(ERROR_REASONS[0])

        self.save_step_btn = ctk.CTkButton(
            right,
            text="Bu Adımı Kaydet ve Sıradakine Geç",
            command=self._on_save_review_step,
        )
        self.save_step_btn.grid(row=6, column=0, sticky="ew", padx=14, pady=(12, 8))

        self.review_log_box = ctk.CTkTextbox(right, height=150, fg_color=PANEL_DARK)
        self.review_log_box.grid(row=7, column=0, sticky="nsew", padx=14, pady=(4, 14))
        self.review_log_box.configure(state="disabled")

    def _render_dyb_rows(self, mode: str, single_subject: str) -> None:
        for child in self.dyb_frame.winfo_children():
            child.destroy()
        self._dyb_entries.clear()

        if mode == "TYT":
            row_subjects = TYT_SUBJECTS
        elif mode == "AYT":
            row_subjects = AYT_SUBJECTS
        else:
            row_subjects = [single_subject]

        ctk.CTkLabel(self.dyb_frame, text="Ders", text_color=TEXT_SECONDARY, anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 6)
        )
        ctk.CTkLabel(self.dyb_frame, text="D", text_color=TEXT_SECONDARY, anchor="center").grid(
            row=0, column=1, padx=2
        )
        ctk.CTkLabel(self.dyb_frame, text="Y", text_color=TEXT_SECONDARY, anchor="center").grid(
            row=0, column=2, padx=2
        )
        ctk.CTkLabel(self.dyb_frame, text="B", text_color=TEXT_SECONDARY, anchor="center").grid(
            row=0, column=3, padx=(2, 0)
        )

        for idx, subj in enumerate(row_subjects, start=1):
            ctk.CTkLabel(self.dyb_frame, text=subj, text_color=TEXT_PRIMARY, anchor="w").grid(
                row=idx, column=0, sticky="w", padx=(0, 6), pady=2
            )

            e_d = ctk.CTkEntry(self.dyb_frame, width=56)
            e_d.grid(row=idx, column=1, padx=2, pady=2)
            e_d.insert(0, "0")
            e_d.bind("<KeyRelease>", lambda _e: self._recalculate_preview())

            e_y = ctk.CTkEntry(self.dyb_frame, width=56)
            e_y.grid(row=idx, column=2, padx=2, pady=2)
            e_y.insert(0, "0")
            e_y.bind("<KeyRelease>", lambda _e: self._recalculate_preview())

            e_b = ctk.CTkEntry(self.dyb_frame, width=56)
            e_b.grid(row=idx, column=3, padx=(2, 0), pady=2)
            e_b.insert(0, "0")
            e_b.bind("<KeyRelease>", lambda _e: self._recalculate_preview())

            self._dyb_entries[subj] = (e_d, e_y, e_b)

    def _parse_entry_int(self, entry: ctk.CTkEntry) -> int:
        try:
            return max(0, int(entry.get().strip() or "0"))
        except ValueError:
            return 0

    def _collect_subject_dyb(self) -> list[tuple[str, int, int, int]]:
        """Döner: [(ders, dogru, yanlis, bos), ...]"""
        collected: list[tuple[str, int, int, int]] = []
        for subj, (e_d, e_y, e_b) in self._dyb_entries.items():
            collected.append((
                subj,
                self._parse_entry_int(e_d),
                self._parse_entry_int(e_y),
                self._parse_entry_int(e_b),
            ))
        return collected

    def _recalculate_preview(self) -> tuple[float, float]:
        rows = self._collect_subject_dyb()
        tot_c = sum(r[1] for r in rows)
        tot_w = sum(r[2] for r in rows)
        tot_b = sum(r[3] for r in rows)
        net, acc = calculate_session_stats(tot_c, tot_w, tot_b)
        self.stats_lbl.configure(text=f"Toplam Net: {net:.2f} | Başarı: %{acc:.2f}")
        return net, acc

    def _active_review_subject(self) -> str:
        if 0 <= self._current_step_idx < len(self._review_steps):
            return self._review_steps[self._current_step_idx].subject
        if self.type_menu.get() in ("BRANS", "TEST"):
            return self.subject_menu.get()
        return TYT_SUBJECTS[0]

    def _reload_topics_for_subject(self) -> None:
        self._topic_options_map.clear()
        subj = self._active_review_subject()
        q = self.topic_filter_entry.get()
        exam_filter = self._active_exam_type_filter()

        merged_topics: list[tuple[str, str | None, str]] = []
        seen_ids: set[str] = set()

        for cand_subj in _subject_search_candidates(subj):
            found = get_topics_by_subject(
                subject=cand_subj,
                query_text=q,
                db_path=DB_PATH,
                exam_type=exam_filter,
            )
            for topic_id, ex_type, label in found:
                if topic_id not in seen_ids:
                    seen_ids.add(topic_id)
                    merged_topics.append((topic_id, ex_type, label))

        # Eğer sınav filtresi yüzünden boş döndüyse sınav filtresiz tekrar dene
        if not merged_topics and exam_filter:
            for cand_subj in _subject_search_candidates(subj):
                found = get_topics_by_subject(
                    subject=cand_subj,
                    query_text=q,
                    db_path=DB_PATH,
                    exam_type=None,
                )
                for topic_id, ex_type, label in found:
                    if topic_id not in seen_ids:
                        seen_ids.add(topic_id)
                        merged_topics.append((topic_id, ex_type, label))

        labels: list[str] = []
        for topic_id, _exam_type, label in merged_topics:
            self._topic_options_map[label] = topic_id
            labels.append(label)

        if not labels:
            labels = [f"[{subj}] Konu bulunamadı"]

        self.topic_menu.configure(values=labels)
        self.topic_menu.set(labels[0])

    def _on_type_or_subject_changed(self) -> None:
        mode = self.type_menu.get()
        subj = self.subject_menu.get()
        is_practice = mode in ("BRANS", "TEST")

        if is_practice:
            self.subject_lbl.grid()
            self.subject_menu.grid()
        else:
            self.subject_lbl.grid_remove()
            self.subject_menu.grid_remove()

        self._render_dyb_rows(mode=mode, single_subject=subj)
        self._recalculate_preview()
        self._reload_topics_for_subject()
        self._refresh_progress_summary()

    def _on_save_stage1(self) -> None:
        mode = self.type_menu.get()
        self._active_session_mode = mode
        title = self.title_entry.get().strip()
        session_date = self.date_entry.get().strip() or self.today_str
        dyb_rows = self._collect_subject_dyb()
        total_net, _ = self._recalculate_preview()

        if mode in ("BRANS", "TEST"):
            subj, c, w, b = dyb_rows[0]
            session_id = save_practice_session(
                session_type=mode,
                subject=subj,
                title=title,
                session_date=session_date,
                correct=c,
                wrong=w,
                blank=b,
                db_path=DB_PATH,
            )
            self._active_ref_type = "PRACTICE"
            self._active_ref_id = session_id
            step_inputs = [(subj, w, b)]

            if mode == "BRANS":
                record_xp_event(
                    source_type="exam_branch",
                    source_ref=f"practice:{session_id}",
                    event_date=session_date,
                    db_path=DB_PATH,
                )
            else:
                total_q = c + w + b
                record_xp_event(
                    source_type="test_questions",
                    source_ref=f"practice:{session_id}",
                    question_count=total_q,
                    event_date=session_date,
                    db_path=DB_PATH,
                )
        else:
            net_map = {
                "Türkçe": "net_turkce",
                "Sosyal": "net_sosyal",
                "Matematik": "net_matematik",
                "Fen": "net_fen",
                "AYT Matematik": "net_ayt_mat",
                "Fizik": "net_ayt_fen",
            }
            col_nets: dict[str, float] = {}
            for subj, c, w, _b in dyb_rows:
                s_net, _ = calculate_session_stats(c, w, 0)
                target_col = net_map.get(subj)
                if target_col:
                    col_nets[target_col] = round(col_nets.get(target_col, 0.0) + s_net, 2)

            with sqlite3.connect(DB_PATH) as conn:
                cur = conn.execute(
                    """
                    INSERT INTO exams (
                        title, exam_type, exam_date,
                        net_turkce, net_sosyal, net_matematik, net_fen,
                        net_ayt_mat, net_ayt_fen, total_net
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        title or f"{mode} Deneme",
                        mode,
                        session_date,
                        col_nets.get("net_turkce"),
                        col_nets.get("net_sosyal"),
                        col_nets.get("net_matematik"),
                        col_nets.get("net_fen"),
                        col_nets.get("net_ayt_mat"),
                        col_nets.get("net_ayt_fen"),
                        total_net,
                    ),
                )
                conn.commit()
                self._active_ref_type = "EXAM"
                self._active_ref_id = int(cur.lastrowid)

            record_xp_event(
                source_type="exam_full",
                source_ref=f"exam:{self._active_ref_id}",
                event_date=session_date,
                db_path=DB_PATH,
            )

            step_inputs = [(subj, w, b) for subj, _c, w, b in dyb_rows]

        # 2. Aşama: Ders sırasına göre tüm Yanlış ve Boşları kuyruğa al
        self._review_steps = build_multi_subject_review_steps(step_inputs)
        self._current_step_idx = 0
        self.topic_filter_entry.delete(0, "end")
        self._refresh_step_ui()
        self._refresh_progress_summary()

    def _refresh_step_ui(self) -> None:
        if self._current_step_idx >= len(self._review_steps):
            self.step_status_lbl.configure(text="Tüm yanlış/boş adımları tamamlandı.")
            self.save_step_btn.configure(state="disabled")
            self._reload_topics_for_subject()
            return

        step = self._review_steps[self._current_step_idx]
        kind_tr = "Yanlış" if step.outcome_type == "YANLIS" else "Boş"
        self.step_status_lbl.configure(
            text=f"Adım {step.step_index}/{step.total_steps}: [{step.subject}] {step.item_order}. {kind_tr}"
        )
        self.save_step_btn.configure(state="normal")
        self._reload_topics_for_subject()

    def _on_save_review_step(self) -> None:
        if self._current_step_idx >= len(self._review_steps):
            return

        selected_label = self.topic_menu.get()
        topic_code = self._topic_options_map.get(selected_label)
        if not topic_code:
            self.step_status_lbl.configure(text="Lütfen geçerli bir konu seçin.")
            return

        step = self._review_steps[self._current_step_idx]
        reason = self.reason_menu.get()

        save_review_item(
            db_path=DB_PATH,
            session_ref_type=self._active_ref_type,
            session_ref_id=self._active_ref_id,
            subject=step.subject,
            outcome_type=step.outcome_type,
            item_order=step.item_order,
            topic_code=topic_code,
            error_reason=reason,
        )

        self.review_log_box.configure(state="normal")
        self.review_log_box.insert(
            "end",
            f"✔ [{step.subject}] {step.item_order}. {step.outcome_type} | {topic_code} | {reason}\n",
        )
        self.review_log_box.configure(state="disabled")

        self._current_step_idx += 1
        self.topic_filter_entry.delete(0, "end")
        self._refresh_step_ui()

    def _refresh_progress_summary(self) -> None:
        mode = self.type_menu.get()
        subj = self.subject_menu.get() if mode in ("BRANS", "TEST") else None
        summary = get_practice_progress(subject=subj, db_path=DB_PATH)

        lines = [
            f"Branş/Test Özeti ({subj or 'Tümü'}):",
            f"Oturum: {summary['session_count']} | Soru: {summary['total_questions']} | Başarı: %{summary['avg_accuracy']}",
        ]
        for r in summary["rows"][-5:]:
            lines.append(f" • {r[4]} | [{r[1]}] {r[2]}: {r[8]:.2f} Net (%{r[9]:.1f})")

        self.progress_box.configure(state="normal")
        self.progress_box.delete("1.0", "end")
        self.progress_box.insert("1.0", "\n".join(lines))
        self.progress_box.configure(state="disabled")

    def refresh(self) -> None:
        self._reload_topics_for_subject()
        self._refresh_progress_summary()