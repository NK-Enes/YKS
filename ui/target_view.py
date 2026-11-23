import customtkinter as ctk

from config import DB_PATH
from db.repositories.target_repository import create_target, delete_target
from engine.target_analyzer import analyze_targets
from sync.target_sync import sync_targets_from_url
from themes.theme import (
    ACCENT_AMBER,
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_RED,
    BORDER_DARK,
    CARD_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class TargetView(ctk.CTkFrame):
    def __init__(self, master: ctk.CTkBaseClass, app: object) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(
            self,
            text="HEDEF ANALİZİ & OPSİYONEL SENKRONİZASYON",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, padx=18, pady=(16, 4), sticky="w")

        ctk.CTkLabel(
            self,
            text="Not: Durumlar (Safe / Borderline / Far) mevcut deneme neti ile hedef net arasındaki farka dayalı göstergelerdir; kesin yerleştirme tahmini değildir.",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_SECONDARY,
        ).grid(row=1, column=0, padx=18, pady=(0, 8), sticky="w")

        # Yeni hedef ekleme + opsiyonel URL senkronizasyonu
        form_card = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        form_card.grid(row=2, column=0, padx=18, pady=(0, 10), sticky="ew")
        form_card.grid_columnconfigure(1, weight=1)

        self.exam_type_var = ctk.StringVar(value="TYT")
        ctk.CTkOptionMenu(form_card, values=["TYT", "AYT"], variable=self.exam_type_var, width=90).grid(
            row=0, column=0, padx=(12, 6), pady=(10, 6)
        )

        self.program_entry = ctk.CTkEntry(
            form_card, placeholder_text="Üniversite / Bölüm Hedefi (Örn: ODTÜ Bilgisayar Müh.)"
        )
        self.program_entry.grid(row=0, column=1, padx=6, pady=(10, 6), sticky="ew")

        self.net_entry = ctk.CTkEntry(form_card, width=90, placeholder_text="Hedef Net")
        self.net_entry.grid(row=0, column=2, padx=6, pady=(10, 6))

        ctk.CTkButton(
            form_card,
            text="Hedef Ekle",
            width=100,
            fg_color=ACCENT_GREEN,
            text_color="#06160C",
            hover_color="#16A34A",
            command=self._add_target,
        ).grid(row=0, column=3, padx=(6, 12), pady=(10, 6))

        self.sync_url_entry = ctk.CTkEntry(
            form_card, placeholder_text="Opsiyonel JSON Hedef URL'si (İnternet yoksa yerel veri korunur)"
        )
        self.sync_url_entry.grid(row=1, column=0, columnspan=3, padx=(12, 6), pady=(0, 10), sticky="ew")

        ctk.CTkButton(
            form_card,
            text="Senkronize Et",
            width=100,
            fg_color=ACCENT_BLUE,
            text_color="#06101C",
            hover_color="#0284C7",
            command=self._sync_targets,
        ).grid(row=1, column=3, padx=(6, 12), pady=(0, 10))

        self.status_lbl = ctk.CTkLabel(
            self, text="", font=ctk.CTkFont(size=12), text_color=TEXT_SECONDARY
        )
        self.status_lbl.grid(row=3, column=0, padx=18, pady=(0, 4), sticky="nw")

        self.target_list = ctk.CTkScrollableFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        self.target_list.grid(row=3, column=0, padx=18, pady=(24, 18), sticky="nsew")
        self.target_list.grid_columnconfigure(0, weight=1)

    @staticmethod
    def _status_color(status: str) -> str:
        if status == "Safe":
            return ACCENT_GREEN
        if status == "Borderline":
            return ACCENT_AMBER
        return ACCENT_RED

    def _add_target(self) -> None:
        program = self.program_entry.get().strip()
        net_raw = self.net_entry.get().strip().replace(",", ".")
        if not program or not net_raw:
            self.status_lbl.configure(text="Program adı ve hedef net girilmelidir.", text_color=ACCENT_RED)
            return

        try:
            target_net = float(net_raw)
            create_target(
                exam_type=self.exam_type_var.get(),
                program_name=program,
                target_net=target_net,
                source="local",
                db_path=DB_PATH,
            )
            self.program_entry.delete(0, "end")
            self.net_entry.delete(0, "end")
            self.status_lbl.configure(text="Hedef eklendi.", text_color=ACCENT_GREEN)
            self.refresh()
        except Exception as exc:
            self.status_lbl.configure(text=f"Hata: {exc}", text_color=ACCENT_RED)

    def _sync_targets(self) -> None:
        url = self.sync_url_entry.get().strip()
        if not url:
            self.status_lbl.configure(
                text="Senkronizasyon için bir JSON URL'si girin; çevrimdışı modda yerel hedefler kullanılır.",
                text_color=ACCENT_AMBER,
            )
            return

        res = sync_targets_from_url(url=url, db_path=DB_PATH)
        color = ACCENT_GREEN if res.get("synced") else ACCENT_AMBER
        self.status_lbl.configure(text=str(res.get("message", "")), text_color=color)
        self.refresh()

    def _remove_target(self, target_id: int) -> None:
        delete_target(target_id, db_path=DB_PATH)
        self.refresh()

    def refresh(self) -> None:
        for child in self.target_list.winfo_children():
            child.destroy()

        comparisons = analyze_targets(db_path=DB_PATH)
        if not comparisons:
            ctk.CTkLabel(
                self.target_list,
                text="Henüz hedef kaydı bulunmuyor.",
                text_color=TEXT_SECONDARY,
            ).grid(row=0, column=0, padx=14, pady=14, sticky="w")
            return

        for idx, item in enumerate(comparisons):
            row = ctk.CTkFrame(
                self.target_list,
                fg_color="#101726",
                corner_radius=8,
                border_width=1,
                border_color=BORDER_DARK,
            )
            row.grid(row=idx, column=0, padx=8, pady=4, sticky="ew")
            row.grid_columnconfigure(0, weight=1)

            diff_str = f"+{item.net_difference:.2f}" if item.net_difference >= 0 else f"{item.net_difference:.2f}"
            ctk.CTkLabel(
                row,
                text=f"[{item.exam_type}] {item.program_name}  —  Mevcut: {item.current_net:.2f} | Hedef: {item.target_net:.2f} (Fark: {diff_str})",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=TEXT_PRIMARY,
            ).grid(row=0, column=0, padx=12, pady=8, sticky="w")

            ctk.CTkLabel(
                row,
                text=item.status,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=self._status_color(item.status),
            ).grid(row=0, column=1, padx=8, pady=8)

            ctk.CTkButton(
                row,
                text="Sil",
                width=54,
                height=26,
                fg_color="#3B161A",
                hover_color=ACCENT_RED,
                command=lambda tid=item.target_id: self._remove_target(tid),
            ).grid(row=0, column=2, padx=(4, 12), pady=8)