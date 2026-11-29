# Dosya: ui/topic_detail_modal.py
from pathlib import Path
import customtkinter as ctk

from config import DB_PATH
from engine.topic_history import (
    classify_last5_pattern,
    format_tr_subject,
    get_topic_last5_days_errors,
    get_topic_last5_exam_errors,
)
from themes.theme import BORDER_DARK, CARD_DARK, PANEL_DARK, TEXT_PRIMARY, TEXT_SECONDARY


class TopicDetailModal(ctk.CTkToplevel):
    def __init__(self, master, topic_item, db_path: Path = DB_PATH) -> None:
        super().__init__(master)
        self.topic_item = topic_item
        self.db_path = db_path

        title_name = getattr(topic_item, "topic_name", None) or getattr(topic_item, "topic_id", "Konu")
        raw_subj = getattr(topic_item, "subject", "")
        raw_exam = getattr(topic_item, "exam_type", None)
        tr_subj = format_tr_subject(raw_subj, raw_exam)

        self.title(f"Konu Detayı — {tr_subj}: {title_name}")
        self.geometry("680x440")
        self.configure(fg_color=PANEL_DARK)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header(tr_subj, title_name)
        self._build_chart_area()

    def _build_header(self, tr_subj: str, title_name: str) -> None:
        top = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 10))
        top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top,
            text=f"{tr_subj} — {title_name}".strip(" —"),
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 2))

        topic_key = str(
            getattr(self.topic_item, "topic_code", None)
            or getattr(self.topic_item, "topic_id", "")
        )
        last5_exams = get_topic_last5_exam_errors(topic_key, db_path=self.db_path)
        status_txt, status_col, series_str = classify_last5_pattern(last5_exams)

        avg5 = float(getattr(self.topic_item, "avg5", 0.0) or 0.0)
        avg10 = float(getattr(self.topic_item, "avg10", 0.0) or 0.0)
        prio = float(getattr(self.topic_item, "priority_score", 0.0) or 0.0)

        ctk.CTkLabel(
            top,
            text=f"Durum: {status_txt} ({series_str})   |   Avg5: {avg5:.3f}   |   Avg10: {avg10:.3f}   |   Öncelik: {prio:.3f}",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=status_col,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 10))

    def _build_chart_area(self) -> None:
        chart_card = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        chart_card.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        chart_card.grid_columnconfigure(0, weight=1)
        chart_card.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            chart_card,
            text="Son 5 Gün Hata / Boş Bar Grafiği",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))

        topic_key = str(
            getattr(self.topic_item, "topic_code", None)
            or getattr(self.topic_item, "topic_id", "")
        )
        day_points = get_topic_last5_days_errors(topic_key, db_path=self.db_path)

        canvas = ctk.CTkCanvas(
            chart_card,
            bg=PANEL_DARK,
            highlightthickness=0,
            height=240,
        )
        canvas.grid(row=1, column=0, sticky="nsew", padx=14, pady=(4, 14))
        canvas.bind("<Configure>", lambda _e, pts=day_points: self._draw_bars(canvas, pts))

    def _draw_bars(self, canvas: ctk.CTkCanvas, points: list[tuple[str, int]]) -> None:
        canvas.delete("all")
        w = max(300, canvas.winfo_width())
        h = max(180, canvas.winfo_height())

        pad_l, pad_r, pad_t, pad_b = 44, 20, 26, 44
        plot_w = max(40, w - pad_l - pad_r)
        plot_h = max(40, h - pad_t - pad_b)

        max_val = max(1, max((cnt for _d, cnt in points), default=1))

        # Yatay kılavuz ve eksenler
        canvas.create_line(pad_l, pad_t, pad_l, pad_t + plot_h, fill="#475569", width=1)
        canvas.create_line(pad_l, pad_t + plot_h, pad_l + plot_w, pad_t + plot_h, fill="#475569", width=1)

        n = max(1, len(points))
        slot_w = plot_w / n
        bar_w = max(18.0, min(56.0, slot_w * 0.5))

        for i, (d_label, cnt) in enumerate(points):
            bar_h = (cnt / max_val) * (plot_h - 12)
            x_center = pad_l + (i + 0.5) * slot_w
            x0 = x_center - bar_w / 2.0
            y1 = pad_t + plot_h
            y0 = y1 - bar_h

            bar_color = "#F87171" if cnt > 0 else "#334155"
            canvas.create_rectangle(x0, y0, x0 + bar_w, y1, fill=bar_color, outline="")

            canvas.create_text(
                x_center,
                max(pad_t + 8, y0 - 10),
                text=str(cnt),
                fill=TEXT_PRIMARY if cnt > 0 else TEXT_SECONDARY,
                font=("Segoe UI", 10, "bold"),
            )
            short_d = d_label[5:] if len(d_label) >= 10 else d_label
            canvas.create_text(
                x_center,
                y1 + 16,
                text=short_d,
                fill="#94A3B8",
                font=("Segoe UI", 10),
            )