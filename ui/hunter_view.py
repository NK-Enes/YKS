import customtkinter as ctk

from config import DB_PATH, RANK_THRESHOLDS
from db.repositories.hunter_repository import get_hunter_status, list_xp_transactions
from engine.hunter_engine import calculate_level_from_total_xp
from themes.theme import (
    ACCENT_BLUE,
    ACCENT_PURPLE,
    BORDER_DARK,
    CARD_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class HunterView(ctk.CTkFrame):
    def __init__(self, master: ctk.CTkBaseClass, app: object) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self,
            text="HUNTER PROFILE — RÜTBE & XP İLERLEMESİ",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, padx=18, pady=(16, 8), sticky="w")

        status_card = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        status_card.grid(row=1, column=0, padx=18, pady=(0, 10), sticky="ew")
        status_card.grid_columnconfigure(0, weight=1)

        self.rank_lbl = ctk.CTkLabel(
            status_card,
            text="RÜTBE E  |  SEVİYE 1",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=ACCENT_PURPLE,
        )
        self.rank_lbl.grid(row=0, column=0, padx=16, pady=(12, 4), sticky="w")

        self.xp_lbl = ctk.CTkLabel(
            status_card,
            text="XP: 0 / 100 (Toplam XP: 0)",
            font=ctk.CTkFont(size=13),
            text_color=TEXT_PRIMARY,
        )
        self.xp_lbl.grid(row=1, column=0, padx=16, pady=(0, 6), sticky="w")

        self.progress_bar = ctk.CTkProgressBar(status_card, progress_color=ACCENT_PURPLE)
        self.progress_bar.set(0.0)
        self.progress_bar.grid(row=2, column=0, padx=16, pady=(0, 8), sticky="ew")

        thresholds_text = "Rütbe Eşikleri: " + ", ".join(
            f"{r} (Lv.{lo}+)" if hi is None else f"{r} (Lv.{lo}-{hi})"
            for r, lo, hi in RANK_THRESHOLDS
        )
        ctk.CTkLabel(
            status_card,
            text=thresholds_text,
            font=ctk.CTkFont(size=11),
            text_color=TEXT_SECONDARY,
        ).grid(row=3, column=0, padx=16, pady=(0, 12), sticky="w")

        tx_card = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        tx_card.grid(row=2, column=0, padx=18, pady=(0, 18), sticky="nsew")
        tx_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tx_card,
            text="SON XP İŞLEMLERİ",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=ACCENT_BLUE,
        ).grid(row=0, column=0, padx=16, pady=(12, 6), sticky="w")

        self.tx_body = ctk.CTkLabel(
            tx_card,
            text="Henüz XP işlemi kaydı bulunmuyor.",
            justify="left",
            anchor="nw",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_PRIMARY,
        )
        self.tx_body.grid(row=1, column=0, padx=16, pady=(0, 12), sticky="nsew")

    def refresh(self) -> None:
        status = get_hunter_status(DB_PATH)
        total_xp = int(status["total_xp"])
        level, cur_xp, needed_xp = calculate_level_from_total_xp(total_xp)
        rank = str(status["rank"])

        self.rank_lbl.configure(text=f"RÜTBE {rank}  |  SEVİYE {level}")
        self.xp_lbl.configure(text=f"Seviye İlerlemesi: {cur_xp} / {needed_xp} XP   |   Toplam XP: {total_xp}")
        ratio = min(1.0, max(0.0, cur_xp / needed_xp)) if needed_xp > 0 else 0.0
        self.progress_bar.set(ratio)

        tx_rows = list_xp_transactions(limit=12, db_path=DB_PATH)
        if not tx_rows:
            self.tx_body.configure(text="Henüz XP işlemi kaydı bulunmuyor.")
        else:
            lines = [
                f"• Görev #{tx['quest_id']}  →  +{tx['amount']} XP  ({str(tx['created_at'])[:19]})"
                for tx in tx_rows
            ]
            self.tx_body.configure(text="\n".join(lines))