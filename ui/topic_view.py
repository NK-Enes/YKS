import customtkinter as ctk

from config import DB_PATH
from engine.topic_analyzer import analyze_topics_for_exam_type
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


class TopicView(ctk.CTkFrame):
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
            text="KONU ANALİZİ — AVG5 / AVG10",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w")

        self.exam_type_var = ctk.StringVar(value="TYT")
        ctk.CTkSegmentedButton(
            top_bar,
            values=["TYT", "AYT"],
            variable=self.exam_type_var,
            command=lambda _: self.refresh(),
        ).grid(row=0, column=1, padx=(8, 0))

        self.filter_var = ctk.StringVar(value="Tümü")
        ctk.CTkOptionMenu(
            top_bar,
            values=["Tümü", "Active Weakness", "Persistent Weakness", "Improving Topic", "Stable Topic"],
            variable=self.filter_var,
            command=lambda _: self.refresh(),
        ).grid(row=0, column=2, padx=(8, 0))

        legend = ctk.CTkLabel(
            self,
            text="Sınıflar: Active Weakness (Son 5'te artış) | Persistent Weakness (Kalıcı zayıflık) | Improving Topic (Toparlanıyor) | Stable Topic (Stabil)",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_SECONDARY,
        )
        legend.grid(row=1, column=0, padx=18, pady=(0, 8), sticky="w")

        self.scroll_list = ctk.CTkScrollableFrame(
            self,
            fg_color=CARD_DARK,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DARK,
        )
        self.scroll_list.grid(row=2, column=0, padx=18, pady=(0, 18), sticky="nsew")
        self.scroll_list.grid_columnconfigure(0, weight=1)

    @staticmethod
    def _badge_color(classification: str) -> str:
        if classification == "Active Weakness":
            return ACCENT_RED
        if classification == "Persistent Weakness":
            return ACCENT_AMBER
        if classification == "Improving Topic":
            return ACCENT_BLUE
        return ACCENT_GREEN

    def refresh(self) -> None:
        for child in self.scroll_list.winfo_children():
            child.destroy()

        exam_type = self.exam_type_var.get()
        selected_class = self.filter_var.get()

        results = analyze_topics_for_exam_type(exam_type=exam_type, db_path=DB_PATH)
        if selected_class != "Tümü":
            results = [r for r in results if r.classification == selected_class]

        if not results:
            ctk.CTkLabel(
                self.scroll_list,
                text="Seçili filtreye uygun konu kaydı bulunamadı.",
                text_color=TEXT_SECONDARY,
            ).grid(row=0, column=0, padx=14, pady=14, sticky="w")
            return

        for idx, item in enumerate(results):
            row_frame = ctk.CTkFrame(
                self.scroll_list,
                fg_color="#101726",
                corner_radius=8,
                border_width=1,
                border_color=BORDER_DARK,
            )
            row_frame.grid(row=idx, column=0, padx=8, pady=4, sticky="ew")
            row_frame.grid_columnconfigure(1, weight=1)

            ctk.CTkLabel(
                row_frame,
                text=f"{idx + 1}. {item.subject} — {item.topic_name}",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=TEXT_PRIMARY,
            ).grid(row=0, column=0, padx=12, pady=(8, 2), sticky="w")

            ctk.CTkLabel(
                row_frame,
                text=item.classification,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=self._badge_color(item.classification),
            ).grid(row=0, column=1, padx=12, pady=(8, 2), sticky="e")

            ctk.CTkLabel(
                row_frame,
                text=f"Avg5: {item.avg5:.3f}   |   Avg10: {item.avg10:.3f}   |   Öncelik Skoru: {item.priority_score:.3f}   |   Ağırlık: {item.weight:.1f}",
                font=ctk.CTkFont(size=11),
                text_color=TEXT_SECONDARY,
            ).grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 8), sticky="w")