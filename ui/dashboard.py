import customtkinter as ctk

from config import DB_PATH
from db.repositories.exam_repository import list_exams
from db.repositories.hunter_repository import get_hunter_status
from db.repositories.quest_repository import get_quests_by_date
from engine.hunter_engine import calculate_level_from_total_xp
from engine.topic_analyzer import analyze_topics_for_exam_type
from themes.theme import (
    ACCENT_AMBER,
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_PURPLE,
    CARD_DARK,
    BORDER_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class DashboardView(ctk.CTkFrame):
    def __init__(self, master: ctk.CTkBaseClass, app: object) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app

        self.grid_columnconfigure((0, 1, 2), weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkLabel(
            self,
            text="SYSTEM STATUS — DASHBOARD",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        header.grid(row=0, column=0, columnspan=3, padx=18, pady=(16, 10), sticky="w")

        # Üst özet kartları
        self.hunter_card = self._create_stat_card(0, "AVCI DURUMU", ACCENT_PURPLE)
        self.tyt_card = self._create_stat_card(1, "SON TYT NETİ", ACCENT_BLUE)
        self.ayt_card = self._create_stat_card(2, "SON AYT NETİ", ACCENT_GREEN)

        # Alt sol: Öncelikli Zayıf Konular
        self.weak_frame = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        self.weak_frame.grid(row=2, column=0, columnspan=2, padx=(18, 8), pady=(6, 18), sticky="nsew")
        self.weak_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.weak_frame,
            text="ÖNCELİKLİ ÇALIŞMA KONULARI (AVG5 BAZLI)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=ACCENT_AMBER,
        ).grid(row=0, column=0, padx=14, pady=(12, 6), sticky="w")

        self.weak_body = ctk.CTkLabel(
            self.weak_frame,
            text="Henüz analiz verisi yok.",
            justify="left",
            anchor="nw",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_PRIMARY,
        )
        self.weak_body.grid(row=1, column=0, padx=14, pady=(0, 12), sticky="nsew")

        # Alt sağ: Bugünkü Görevler Özeti
        self.quest_frame = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        self.quest_frame.grid(row=2, column=2, padx=(8, 18), pady=(6, 18), sticky="nsew")
        self.quest_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.quest_frame,
            text="GÜNLÜK GÖREVLER",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=ACCENT_BLUE,
        ).grid(row=0, column=0, padx=14, pady=(12, 6), sticky="w")

        self.quest_body = ctk.CTkLabel(
            self.quest_frame,
            text="Görev bulunmuyor.",
            justify="left",
            anchor="nw",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_PRIMARY,
        )
        self.quest_body.grid(row=1, column=0, padx=14, pady=(0, 12), sticky="nsew")

    def _create_stat_card(self, col: int, title: str, accent: str) -> ctk.CTkLabel:
        card = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        padx_val = (18, 8) if col == 0 else ((8, 18) if col == 2 else 8)
        card.grid(row=1, column=col, padx=padx_val, pady=6, sticky="ew")

        ctk.CTkLabel(
            card,
            text=title,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=TEXT_SECONDARY,
        ).pack(anchor="w", padx=14, pady=(10, 2))

        val_lbl = ctk.CTkLabel(
            card,
            text="-",
            justify="left",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=accent,
        )
        val_lbl.pack(anchor="w", padx=14, pady=(0, 12))
        return val_lbl

    def refresh(self) -> None:
        today = getattr(self.app, "today_str", None)
        if not today:
            from datetime import date
            today = date.today().isoformat()

        hunter = get_hunter_status(DB_PATH)
        level, cur_xp, next_xp = calculate_level_from_total_xp(int(hunter["total_xp"]))
        self.hunter_card.configure(
            text=f"Rütbe {hunter['rank']}  |  Lv.{level}\nXP: {cur_xp}/{next_xp} (Toplam: {hunter['total_xp']})"
        )

        tyt_exams = list_exams(exam_type="TYT", limit=1, db_path=DB_PATH)
        if tyt_exams:
            e = tyt_exams[0]
            self.tyt_card.configure(text=f"{e['total_net']:.2f} Net\n{e['title']} ({e['exam_date']})")
        else:
            self.tyt_card.configure(text="Kayıt yok\nTYT denemesi girin")

        ayt_exams = list_exams(exam_type="AYT", limit=1, db_path=DB_PATH)
        if ayt_exams:
            e = ayt_exams[0]
            self.ayt_card.configure(text=f"{e['total_net']:.2f} Net\n{e['title']} ({e['exam_date']})")
        else:
            self.ayt_card.configure(text="Kayıt yok\nAYT denemesi girin")

        tyt_ranked = analyze_topics_for_exam_type("TYT", db_path=DB_PATH)
        ayt_ranked = analyze_topics_for_exam_type("AYT", db_path=DB_PATH)
        top_weak = [
            item
            for item in sorted(
                tyt_ranked + ayt_ranked,
                key=lambda x: (-x.priority_score, -x.avg5, x.topic_id),
            )
            if item.priority_score > 0
        ][:5]

        if not top_weak:
            self.weak_body.configure(text="Henüz belirgin hata kaydı bulunmuyor.")
        else:
            lines = [
                f"{idx}. [{item.exam_type}] {item.subject} - {item.topic_name} "
                f"(Avg5: {item.avg5:.2f} | {item.classification})"
                for idx, item in enumerate(top_weak, start=1)
            ]
            self.weak_body.configure(text="\n".join(lines))

        quests = get_quests_by_date(today, db_path=DB_PATH)
        if not quests:
            self.quest_body.configure(text="Bugün için görev bulunmuyor.")
        else:
            q_lines = []
            for q in quests:
                prefix = "[OK]" if q["is_completed"] else ("[DEVİR]" if q["is_carryover"] else "[ ]")
                q_lines.append(
                    f"{prefix} {q['title']} ({q['current_count']}/{q['target_count']})"
                )
            self.quest_body.configure(text="\n".join(q_lines))