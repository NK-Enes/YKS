from datetime import date
import customtkinter as ctk

from config import DB_PATH
from db.repositories.topic_repository import seed_topics
from db.schema import initialize_database
from engine.quest_engine import generate_daily_quests
from themes.theme import (
    ACCENT_BLUE,
    BG_DARK,
    BORDER_DARK,
    CARD_DARK,
    PANEL_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    apply_theme,
)

# Dosya: main.py (bootstrap_app içinde)
from pathlib import Path


def bootstrap_app() -> None:
  initialize_database(DB_PATH)
  seed_topics(db_path=DB_PATH)
  generate_daily_quests(quest_date=date.today().isoformat(), db_path=DB_PATH)
  if not Path("data/yks_data.json").exists():
    print("Uyarı: data/yks_data.json bulunamadı.")


class YKSHunterApp(ctk.CTk):
    def __init__(self, today_str: str | None = None) -> None:
        super().__init__()
        apply_theme()

        self.today_str = today_str or date.today().isoformat()
        self.title("YKS HUNTER SYSTEM — Offline MVP")
        self.geometry("1180x760")
        self.minsize(980, 640)
        self.configure(fg_color=BG_DARK)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._sidebar = ctk.CTkFrame(
            self,
            width=220,
            corner_radius=0,
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
        )
        self._sidebar.grid(row=0, column=0, sticky="nsew")
        self._sidebar.grid_rowconfigure(10, weight=1)

        self._content_container = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
        )
        self._content_container.grid(row=0, column=1, sticky="nsew", padx=14, pady=14)
        self._content_container.grid_columnconfigure(0, weight=1)
        self._content_container.grid_rowconfigure(0, weight=1)

        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._active_frame: ctk.CTkFrame | None = None

        self._build_sidebar()
        self._frames: dict[str, ctk.CTkFrame] = {}
        self._init_views()
        self.show_view("dashboard")

    def _build_sidebar(self) -> None:
        title_lbl = ctk.CTkLabel(
            self._sidebar,
            text="SYSTEM",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=ACCENT_BLUE,
        )
        title_lbl.grid(row=0, column=0, padx=18, pady=(20, 4), sticky="w")

        sub_lbl = ctk.CTkLabel(
            self._sidebar,
            text="Offline Hunter Tracker",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_SECONDARY,
        )
        sub_lbl.grid(row=1, column=0, padx=18, pady=(0, 18), sticky="w")

        nav_items = [
            ("dashboard", "Dashboard"),
            ("exam", "Deneme & Hata"),
            ("topic", "Avg5 / Avg10"),
            ("quest", "Günlük Görevler"),
            ("hunter", "Avcı Rütbesi"),
            ("target", "Hedefler"),
        ]

        for idx, (key, label) in enumerate(nav_items, start=2):
            btn = ctk.CTkButton(
                self._sidebar,
                text=label,
                anchor="w",
                height=38,
                corner_radius=8,
                fg_color="transparent",
                hover_color=CARD_DARK,
                text_color=TEXT_PRIMARY,
                command=lambda k=key: self.show_view(k),
            )
            btn.grid(row=idx, column=0, padx=12, pady=4, sticky="ew")
            self._nav_buttons[key] = btn

        date_lbl = ctk.CTkLabel(
            self._sidebar,
            text=f"Tarih: {self.today_str}",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_SECONDARY,
        )
        date_lbl.grid(row=11, column=0, padx=18, pady=16, sticky="sw")

    def _init_views(self) -> None:
        # Geç import edilerek döngüsel bağımlılıklar önlenir
        from ui.dashboard import DashboardView
        from ui.exam_view import ExamView
        from ui.hunter_view import HunterView
        from ui.quest_view import QuestView
        from ui.target_view import TargetView
        from ui.topic_view import TopicView

        self._frames = {
            "dashboard": DashboardView(self._content_container, app=self),
            "exam": ExamView(self._content_container, app=self),
            "topic": TopicView(self._content_container, app=self),
            "quest": QuestView(self._content_container, app=self),
            "hunter": HunterView(self._content_container, app=self),
            "target": TargetView(self._content_container, app=self),
        }

        for frame in self._frames.values():
            frame.grid(row=0, column=0, sticky="nsew")

    def refresh_all_views(self) -> None:
        for frame in self._frames.values():
            if hasattr(frame, "refresh"):
                frame.refresh()

    def show_view(self, name: str) -> None:
        if name not in self._frames:
            return

        for key, btn in self._nav_buttons.items():
            if key == name:
                btn.configure(fg_color=CARD_DARK, text_color=ACCENT_BLUE)
            else:
                btn.configure(fg_color="transparent", text_color=TEXT_PRIMARY)

        target_frame = self._frames[name]
        if hasattr(target_frame, "refresh"):
            target_frame.refresh()
        target_frame.tkraise()
        self._active_frame = target_frame


def bootstrap_app() -> None:
    initialize_database(DB_PATH)
    seed_topics(db_path=DB_PATH)
    generate_daily_quests(quest_date=date.today().isoformat(), db_path=DB_PATH)


def main() -> None:
    bootstrap_app()
    app = YKSHunterApp()
    app.mainloop()


if __name__ == "__main__":
    main()