from datetime import date
import customtkinter as ctk

from config import DB_PATH
from db.repositories.quest_repository import get_quests_by_date
from engine.quest_engine import advance_quest_progress, generate_daily_quests
from themes.theme import (
    ACCENT_AMBER,
    ACCENT_BLUE,
    ACCENT_GREEN,
    BORDER_DARK,
    CARD_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class QuestView(ctk.CTkFrame):
    def __init__(self, master: ctk.CTkBaseClass, app: object) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top_bar = ctk.CTkFrame(self, fg_color="transparent")
        top_bar.grid(row=0, column=0, padx=18, pady=(16, 8), sticky="ew")
        top_bar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top_bar,
            text="DAILY QUESTS — GÜNLÜK GÖREVLER",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            top_bar,
            text="Görevleri Üret / Senkronize Et",
            fg_color=ACCENT_BLUE,
            text_color="#06101C",
            hover_color="#0284C7",
            command=self._ensure_quests,
        ).grid(row=0, column=1)

        self.feedback_lbl = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=ACCENT_GREEN,
        )
        self.feedback_lbl.grid(row=1, column=0, padx=18, pady=(0, 6), sticky="w")

        self.quest_list = ctk.CTkScrollableFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        self.quest_list.grid(row=2, column=0, padx=18, pady=(0, 18), sticky="nsew")
        self.quest_list.grid_columnconfigure(0, weight=1)

    def _today(self) -> str:
        return getattr(self.app, "today_str", date.today().isoformat())

    def _ensure_quests(self) -> None:
        generate_daily_quests(quest_date=self._today(), db_path=DB_PATH)
        self.feedback_lbl.configure(text="Günlük görevler kontrol edildi.", text_color=ACCENT_BLUE)
        self.refresh()

    def _advance(self, quest_id: int, step: int) -> None:
        res = advance_quest_progress(quest_id=quest_id, increment_by=step, db_path=DB_PATH)
        xp_info = res.get("xp_result")
        if xp_info and xp_info.get("awarded"):
            self.feedback_lbl.configure(
                text=f"Görev tamamlandı! +{xp_info['xp_granted']} XP kazanıldı -> Lv.{xp_info['level']} (Rütbe {xp_info['rank']})",
                text_color=ACCENT_GREEN,
            )
        else:
            q = res["quest"]
            self.feedback_lbl.configure(
                text=f"İlerleme güncellendi: {q['current_count']}/{q['target_count']}",
                text_color=ACCENT_AMBER,
            )

        self.refresh()
        if hasattr(self.app, "refresh_all_views"):
            # Mevcut görünümü koruyarak diğer ekranları yenile
            for key, frame in getattr(self.app, "_frames", {}).items():
                if key != "quest" and hasattr(frame, "refresh"):
                    frame.refresh()

    def refresh(self) -> None:
        for child in self.quest_list.winfo_children():
            child.destroy()

        quests = get_quests_by_date(self._today(), db_path=DB_PATH)
        if not quests:
            ctk.CTkLabel(
                self.quest_list,
                text="Bugün için görev bulunmuyor. 'Görevleri Üret' butonuna tıklayabilirsin.",
                text_color=TEXT_SECONDARY,
            ).grid(row=0, column=0, padx=14, pady=14, sticky="w")
            return

        for idx, q in enumerate(quests):
            card = ctk.CTkFrame(
                self.quest_list,
                fg_color="#101726",
                corner_radius=8,
                border_width=1,
                border_color=ACCENT_GREEN if q["is_completed"] else BORDER_DARK,
            )
            card.grid(row=idx, column=0, padx=8, pady=5, sticky="ew")
            card.grid_columnconfigure(0, weight=1)

            tag = " [DEVİR]" if q["is_carryover"] else ""
            status_text = "TAMAMLANDI" if q["is_completed"] else "AKTİF"
            status_color = ACCENT_GREEN if q["is_completed"] else (ACCENT_AMBER if q["is_carryover"] else ACCENT_BLUE)

            ctk.CTkLabel(
                card,
                text=f"{q['title']}{tag}",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=TEXT_PRIMARY,
            ).grid(row=0, column=0, padx=12, pady=(8, 2), sticky="w")

            ctk.CTkLabel(
                card,
                text=f"{status_text}  |  +{q['xp_reward']} XP",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=status_color,
            ).grid(row=0, column=1, padx=12, pady=(8, 2), sticky="e")

            unit_tr = "soru" if q["unit"] == "question" else "dk"
            ctk.CTkLabel(
                card,
                text=f"İlerleme: {q['current_count']} / {q['target_count']} {unit_tr}",
                font=ctk.CTkFont(size=12),
                text_color=TEXT_SECONDARY,
            ).grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")

            if not q["is_completed"]:
                btn_box = ctk.CTkFrame(card, fg_color="transparent")
                btn_box.grid(row=1, column=1, padx=12, pady=(0, 8), sticky="e")

                step_small = 5 if q["unit"] == "question" else 10
                remaining = max(0, int(q["target_count"]) - int(q["current_count"]))

                ctk.CTkButton(
                    btn_box,
                    text=f"+{step_small} {unit_tr}",
                    width=76,
                    height=28,
                    fg_color="#1E293B",
                    hover_color="#334155",
                    command=lambda qid=int(q["id"]), s=step_small: self._advance(qid, s),
                ).pack(side="left", padx=(0, 6))

                ctk.CTkButton(
                    btn_box,
                    text="Bitir",
                    width=64,
                    height=28,
                    fg_color=ACCENT_GREEN,
                    text_color="#06160C",
                    hover_color="#16A34A",
                    command=lambda qid=int(q["id"]), rem=remaining: self._advance(qid, rem),
                ).pack(side="left")