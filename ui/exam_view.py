from datetime import date
import customtkinter as ctk

from config import DB_PATH, REASON_MULTIPLIERS
from db.repositories.exam_repository import (
    create_ayt_exam,
    create_tyt_exam,
    get_mistakes_for_exam,
    list_exams,
    upsert_exam_mistake,
)
from db.repositories.topic_repository import get_topics_by_exam_type
from engine.net_calculator import calculate_ayt_nets, calculate_tyt_nets
from themes.theme import (
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_RED,
    BORDER_DARK,
    CARD_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class ExamView(ctk.CTkFrame):
    def __init__(self, master: ctk.CTkBaseClass, app: object) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._subject_entries: dict[str, tuple[ctk.CTkEntry, ctk.CTkEntry]] = {}
        self._reason_vars: dict[str, ctk.BooleanVar] = {}
        self._topic_map: dict[str, str] = {}
        self._exam_map: dict[str, int] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            self,
            text="DENEME KAYDI & KONU HATA ANALİZİ",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, columnspan=2, padx=18, pady=(16, 10), sticky="w")

        self._build_exam_form()
        self._build_mistake_form()
        self._refresh_topic_dropdown()
        self._refresh_exam_dropdown()

    def _build_exam_form(self) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        card.grid(row=1, column=0, padx=(18, 8), pady=(0, 18), sticky="nsew")
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card,
            text="Yeni Deneme Ekle",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=ACCENT_BLUE,
        ).grid(row=0, column=0, columnspan=3, padx=14, pady=(12, 8), sticky="w")

        ctk.CTkLabel(card, text="Deneme Adı:", text_color=TEXT_SECONDARY).grid(
            row=1, column=0, padx=14, pady=4, sticky="w"
        )
        self.title_entry = ctk.CTkEntry(card, placeholder_text="Örn: 3D TYT Deneme 1")
        self.title_entry.grid(row=1, column=1, columnspan=2, padx=14, pady=4, sticky="ew")

        ctk.CTkLabel(card, text="Sınav Türü:", text_color=TEXT_SECONDARY).grid(
            row=2, column=0, padx=14, pady=4, sticky="w"
        )
        self.exam_type_var = ctk.StringVar(value="TYT")
        self.exam_type_menu = ctk.CTkOptionMenu(
            card,
            values=["TYT", "AYT"],
            variable=self.exam_type_var,
            command=lambda _: self._rebuild_subject_rows(),
        )
        self.exam_type_menu.grid(row=2, column=1, padx=14, pady=4, sticky="ew")

        today_default = getattr(self.app, "today_str", date.today().isoformat())
        self.date_entry = ctk.CTkEntry(card, width=120)
        self.date_entry.insert(0, today_default)
        self.date_entry.grid(row=2, column=2, padx=(0, 14), pady=4, sticky="e")

        ctk.CTkLabel(card, text="Ders", font=ctk.CTkFont(weight="bold")).grid(
            row=3, column=0, padx=14, pady=(8, 2), sticky="w"
        )
        ctk.CTkLabel(card, text="Doğru", font=ctk.CTkFont(weight="bold")).grid(
            row=3, column=1, padx=6, pady=(8, 2)
        )
        ctk.CTkLabel(card, text="Yanlış", font=ctk.CTkFont(weight="bold")).grid(
            row=3, column=2, padx=(6, 14), pady=(8, 2)
        )

        self.subjects_container = ctk.CTkFrame(card, fg_color="transparent")
        self.subjects_container.grid(row=4, column=0, columnspan=3, padx=14, pady=4, sticky="ew")
        self.subjects_container.grid_columnconfigure(0, weight=1)

        self.preview_lbl = ctk.CTkLabel(
            card,
            text="Hesaplanan Toplam Net: 0.00",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=ACCENT_GREEN,
        )
        self.preview_lbl.grid(row=5, column=0, columnspan=3, padx=14, pady=(8, 4), sticky="w")

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=6, column=0, columnspan=3, padx=14, pady=(6, 12), sticky="ew")
        btn_row.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            btn_row,
            text="Net Hesapla",
            fg_color="#1E293B",
            hover_color="#334155",
            command=self._preview_net,
        ).grid(row=0, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            btn_row,
            text="Denemeyi Kaydet",
            fg_color=ACCENT_BLUE,
            text_color="#06101C",
            hover_color="#0284C7",
            command=self._save_exam,
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        self.exam_status_lbl = ctk.CTkLabel(
            card, text="", font=ctk.CTkFont(size=12), text_color=TEXT_SECONDARY
        )
        self.exam_status_lbl.grid(row=7, column=0, columnspan=3, padx=14, pady=(0, 10), sticky="w")

        self._rebuild_subject_rows()

    def _rebuild_subject_rows(self) -> None:
        for child in self.subjects_container.winfo_children():
            child.destroy()
        self._subject_entries.clear()

        exam_type = self.exam_type_var.get()
        subjects = (
            [("turkce", "Türkçe"), ("sosyal", "Sosyal"), ("matematik", "Matematik"), ("fen", "Fen")]
            if exam_type == "TYT"
            else [("ayt_mat", "AYT Matematik"), ("ayt_fen", "AYT Fen")]
        )

        for idx, (key, label) in enumerate(subjects):
            ctk.CTkLabel(self.subjects_container, text=label, text_color=TEXT_PRIMARY).grid(
                row=idx, column=0, pady=3, sticky="w"
            )
            c_entry = ctk.CTkEntry(self.subjects_container, width=70, placeholder_text="0")
            c_entry.insert(0, "0")
            c_entry.grid(row=idx, column=1, padx=6, pady=3)

            w_entry = ctk.CTkEntry(self.subjects_container, width=70, placeholder_text="0")
            w_entry.insert(0, "0")
            w_entry.grid(row=idx, column=2, padx=(6, 0), pady=3)

            self._subject_entries[key] = (c_entry, w_entry)

        self._refresh_topic_dropdown()

    def _collect_answers(self) -> dict[str, tuple[int, int]]:
        parsed: dict[str, tuple[int, int]] = {}
        for key, (c_entry, w_entry) in self._subject_entries.items():
            c_val = int(c_entry.get().strip() or "0")
            w_val = int(w_entry.get().strip() or "0")
            parsed[key] = (c_val, w_val)
        return parsed

    def _preview_net(self) -> None:
        try:
            answers = self._collect_answers()
            if self.exam_type_var.get() == "TYT":
                res = calculate_tyt_nets(answers)
            else:
                res = calculate_ayt_nets(answers)
            self.preview_lbl.configure(
                text=f"Hesaplanan Toplam Net: {res['total_net']:.2f}",
                text_color=ACCENT_GREEN,
            )
        except Exception as exc:
            self.preview_lbl.configure(text=f"Hata: {exc}", text_color=ACCENT_RED)

    def _save_exam(self) -> None:
        title = self.title_entry.get().strip() or f"{self.exam_type_var.get()} Denemesi"
        exam_date = self.date_entry.get().strip() or date.today().isoformat()
        exam_type = self.exam_type_var.get()

        try:
            answers = self._collect_answers()
            if exam_type == "TYT":
                exam_id = create_tyt_exam(title=title, exam_date=exam_date, answers_by_subject=answers, db_path=DB_PATH)
            else:
                exam_id = create_ayt_exam(title=title, exam_date=exam_date, answers_by_subject=answers, db_path=DB_PATH)

            self._preview_net()
            self.exam_status_lbl.configure(
                text=f"Deneme kaydedildi (ID: {exam_id}).", text_color=ACCENT_GREEN
            )
            self.refresh()
            if hasattr(self.app, "refresh_all_views"):
                self.app.refresh_all_views()
        except Exception as exc:
            self.exam_status_lbl.configure(text=f"Kayıt hatası: {exc}", text_color=ACCENT_RED)

    def _build_mistake_form(self) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        card.grid(row=1, column=1, padx=(8, 18), pady=(0, 18), sticky="nsew")
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card,
            text="Konu Bazlı Hata Ekle",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=ACCENT_BLUE,
        ).grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 8), sticky="w")

        ctk.CTkLabel(card, text="Deneme:", text_color=TEXT_SECONDARY).grid(
            row=1, column=0, padx=14, pady=4, sticky="w"
        )
        self.exam_select_var = ctk.StringVar(value="")
        self.exam_dropdown = ctk.CTkOptionMenu(
            card,
            values=["Kayıtlı deneme yok"],
            variable=self.exam_select_var,
            command=lambda _: self._refresh_exam_mistakes_list(),
        )
        self.exam_dropdown.grid(row=1, column=1, padx=14, pady=4, sticky="ew")

        ctk.CTkLabel(card, text="Konu:", text_color=TEXT_SECONDARY).grid(
            row=2, column=0, padx=14, pady=4, sticky="w"
        )
        self.topic_select_var = ctk.StringVar(value="")
        self.topic_dropdown = ctk.CTkOptionMenu(
            card, values=["Konu yok"], variable=self.topic_select_var
        )
        self.topic_dropdown.grid(row=2, column=1, padx=14, pady=4, sticky="ew")

        counts_row = ctk.CTkFrame(card, fg_color="transparent")
        counts_row.grid(row=3, column=0, columnspan=2, padx=14, pady=6, sticky="ew")

        ctk.CTkLabel(counts_row, text="Yanlış:").pack(side="left")
        self.wrong_entry = ctk.CTkEntry(counts_row, width=55)
        self.wrong_entry.insert(0, "1")
        self.wrong_entry.pack(side="left", padx=(4, 10))

        ctk.CTkLabel(counts_row, text="Boş:").pack(side="left")
        self.blank_entry = ctk.CTkEntry(counts_row, width=55)
        self.blank_entry.insert(0, "0")
        self.blank_entry.pack(side="left", padx=(4, 10))

        ctk.CTkLabel(counts_row, text="Şüpheli D:").pack(side="left")
        self.suspect_entry = ctk.CTkEntry(counts_row, width=55)
        self.suspect_entry.insert(0, "0")
        self.suspect_entry.pack(side="left", padx=(4, 0))

        reasons_box = ctk.CTkFrame(card, fg_color="transparent")
        reasons_box.grid(row=4, column=0, columnspan=2, padx=14, pady=4, sticky="w")
        ctk.CTkLabel(
            reasons_box, text="Hata Nedenleri:", font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", pady=(0, 2))

        for reason_key in REASON_MULTIPLIERS:
            var = ctk.BooleanVar(value=(reason_key == "konu_eksigi"))
            self._reason_vars[reason_key] = var
            ctk.CTkCheckBox(reasons_box, text=reason_key, variable=var).pack(anchor="w", pady=1)

        ctk.CTkButton(
            card,
            text="Hatayı Kaydet / Güncelle",
            fg_color=ACCENT_GREEN,
            text_color="#06160C",
            hover_color="#16A34A",
            command=self._save_mistake,
        ).grid(row=5, column=0, columnspan=2, padx=14, pady=8, sticky="ew")

        self.mistake_status_lbl = ctk.CTkLabel(
            card, text="", font=ctk.CTkFont(size=12), text_color=TEXT_SECONDARY
        )
        self.mistake_status_lbl.grid(row=6, column=0, columnspan=2, padx=14, pady=(0, 4), sticky="w")

        self.mistakes_summary_lbl = ctk.CTkLabel(
            card,
            text="",
            justify="left",
            anchor="nw",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_SECONDARY,
        )
        self.mistakes_summary_lbl.grid(row=7, column=0, columnspan=2, padx=14, pady=(0, 12), sticky="nsew")

    def _refresh_topic_dropdown(self) -> None:
        if not hasattr(self, "topic_dropdown"):
            return

        topics = get_topics_by_exam_type(self.exam_type_var.get(), db_path=DB_PATH)
        self._topic_map.clear()
        labels: list[str] = []
        for t in topics:
            label = f"[{t['subject']}] {t['topic_name']} ({t['id']})"
            self._topic_map[label] = str(t["id"])
            labels.append(label)

        if labels:
            self.topic_dropdown.configure(values=labels)
            self.topic_select_var.set(labels[0])
        else:
            self.topic_dropdown.configure(values=["Konu yok"])
            self.topic_select_var.set("Konu yok")

    def _refresh_exam_dropdown(self) -> None:
        if not hasattr(self, "exam_dropdown"):
            return

        exams = list_exams(limit=30, db_path=DB_PATH)
        self._exam_map.clear()
        labels: list[str] = []
        for e in exams:
            label = f"#{e['id']} | [{e['exam_type']}] {e['title']} ({e['total_net']:.2f})"
            self._exam_map[label] = int(e["id"])
            labels.append(label)

        if labels:
            self.exam_dropdown.configure(values=labels)
            if self.exam_select_var.get() not in self._exam_map:
                self.exam_select_var.set(labels[0])
        else:
            self.exam_dropdown.configure(values=["Kayıtlı deneme yok"])
            self.exam_select_var.set("Kayıtlı deneme yok")

        self._refresh_exam_mistakes_list()

    def _refresh_exam_mistakes_list(self) -> None:
        if not hasattr(self, "mistakes_summary_lbl"):
            return

        exam_id = self._exam_map.get(self.exam_select_var.get())
        if not exam_id:
            self.mistakes_summary_lbl.configure(text="")
            return

        rows = get_mistakes_for_exam(exam_id, db_path=DB_PATH)
        if not rows:
            self.mistakes_summary_lbl.configure(text="Bu deneme için henüz konu hatası girilmemiş.")
            return

        lines = [
            f"• {r['topic_name']}: {r['wrong_count']}Y / {r['blank_count']}B / {r['suspect_correct_count']}Ş "
            f"[{', '.join(r['reasons'])}]"
            for r in rows
        ]
        self.mistakes_summary_lbl.configure(text="\n".join(lines))

    def _save_mistake(self) -> None:
        exam_id = self._exam_map.get(self.exam_select_var.get())
        topic_id = self._topic_map.get(self.topic_select_var.get())
        if not exam_id or not topic_id:
            self.mistake_status_lbl.configure(
                text="Önce geçerli bir deneme ve konu seçin.", text_color=ACCENT_RED
            )
            return

        try:
            wrong_val = int(self.wrong_entry.get().strip() or "0")
            blank_val = int(self.blank_entry.get().strip() or "0")
            suspect_val = int(self.suspect_entry.get().strip() or "0")
            selected_reasons = [k for k, var in self._reason_vars.items() if var.get()]

            upsert_exam_mistake(
                exam_id=exam_id,
                topic_id=topic_id,
                wrong_count=wrong_val,
                blank_count=blank_val,
                suspect_correct_count=suspect_val,
                reasons=selected_reasons,
                db_path=DB_PATH,
            )
            self.mistake_status_lbl.configure(text="Konu hatası kaydedildi.", text_color=ACCENT_GREEN)
            self._refresh_exam_mistakes_list()
            if hasattr(self.app, "refresh_all_views"):
                self.app.refresh_all_views()
        except Exception as exc:
            self.mistake_status_lbl.configure(text=f"Hata: {exc}", text_color=ACCENT_RED)

    def refresh(self) -> None:
        self._refresh_topic_dropdown()
        self._refresh_exam_dropdown()