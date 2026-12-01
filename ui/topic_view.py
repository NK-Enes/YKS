# Dosya: ui/topic_view.py
import time
import customtkinter as ctk

from config import DB_PATH
from engine.topic_analyzer import analyze_topics_for_exam_type
from engine.topic_history import (
    classify_last5_pattern,
    format_tr_subject,
    get_topic_last5_exam_errors,
)
from themes.theme import (
    ACCENT_BLUE,
    BORDER_DARK,
    CARD_DARK,
    PANEL_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from ui.topic_detail_modal import TopicDetailModal

STATUS_FILTERS = [
    "Tümü",
    "Acil",
    "Gerileyen",
    "Toparlayan",
    "Geliştirilmeli",
    "Stabil",
]

PAGE_SIZE = 25
CACHE_TTL_SECONDS = 2.0


def _clean_subject_label(raw_subj: str, exam_type: str | None) -> str:
    label = format_tr_subject(raw_subj, exam_type).strip()
    label = (
        label.replace("Chemisrty", "Kimya")
        .replace("Chemistry", "Kimya")
        .replace("Physics", "Fizik")
        .replace("Biology", "Biyoloji")
        .replace("Philosophy", "Felsefe")
    )
    return label


class TopicView(ctk.CTkFrame):
    def __init__(self, master, app=None, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app = app

        self._cached_exam_mode: str | None = None
        self._cached_rows: list[tuple[object, str, str, str, str]] = []
        self._cached_at: float = 0.0
        self._visible_limit: int = PAGE_SIZE
        self._active_modal: TopicDetailModal | None = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_header_and_filters()
        self._build_info_strip()
        self._build_list_area()

        self.refresh(force=True)

    def _build_header_and_filters(self) -> None:
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 6))
        top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top,
            text="KONU ANALİZİ — AVG5 / AVG10",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        filter_bar = ctk.CTkFrame(
            top,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        filter_bar.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        filter_bar.grid_columnconfigure(3, weight=1)

        self.exam_selector = ctk.CTkSegmentedButton(
            filter_bar,
            values=["TYT", "AYT", "Tümü"],
            command=lambda _v: self._on_filter_changed(reload_data=True),
        )
        self.exam_selector.grid(row=0, column=0, padx=(10, 6), pady=8)
        self.exam_selector.set("Tümü")

        self.subject_filter = ctk.CTkOptionMenu(
            filter_bar,
            values=["Tüm Dersler"],
            width=165,
            command=lambda _v: self._on_filter_changed(reload_data=False),
        )
        self.subject_filter.grid(row=0, column=1, padx=6, pady=8)
        self.subject_filter.set("Tüm Dersler")

        self.status_filter = ctk.CTkOptionMenu(
            filter_bar,
            values=STATUS_FILTERS,
            width=165,
            command=lambda _v: self._on_filter_changed(reload_data=False),
        )
        self.status_filter.grid(row=0, column=2, padx=6, pady=8)
        self.status_filter.set("Tümü")

        self.search_entry = ctk.CTkEntry(
            filter_bar,
            placeholder_text="Konu veya ders ara...",
            height=30,
        )
        self.search_entry.grid(row=0, column=3, sticky="ew", padx=6, pady=8)
        self.search_entry.bind(
            "<KeyRelease>", lambda _e: self._on_filter_changed(reload_data=False)
        )

        ctk.CTkButton(
            filter_bar,
            text="Yenile",
            width=76,
            height=30,
            fg_color=ACCENT_BLUE,
            command=lambda: self.refresh(force=True),
        ).grid(row=0, column=4, padx=(6, 10), pady=8)

    def _build_info_strip(self) -> None:
        strip = ctk.CTkFrame(self, fg_color="transparent")
        strip.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 6))
        strip.grid_columnconfigure(0, weight=1)

        self.summary_lbl = ctk.CTkLabel(
            strip,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_SECONDARY,
            anchor="w",
        )
        self.summary_lbl.grid(row=0, column=0, sticky="w")

    def _build_list_area(self) -> None:
        self.scroll_list = ctk.CTkScrollableFrame(
            self,
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=12,
        )
        self.scroll_list.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 16))
        self.scroll_list.grid_columnconfigure(0, weight=1)

    def _load_analyzed_rows(
        self, force: bool = False
    ) -> list[tuple[object, str, str, str, str]]:
        mode = self.exam_selector.get()
        now = time.monotonic()
        if (
            not force
            and self._cached_exam_mode == mode
            and (now - self._cached_at) < CACHE_TTL_SECONDS
            and self._cached_rows
        ):
            return self._cached_rows

        if mode == "Tümü":
            raw_items = analyze_topics_for_exam_type(
                "TYT", db_path=DB_PATH
            ) + analyze_topics_for_exam_type("AYT", db_path=DB_PATH)
        else:
            raw_items = analyze_topics_for_exam_type(mode, db_path=DB_PATH)

        enriched: list[tuple[object, str, str, str, str]] = []
        for it in raw_items:
            raw_subj = str(getattr(it, "subject", "") or "")
            exam_t = getattr(it, "exam_type", None) or (
                None if mode == "Tümü" else mode
            )
            tr_subj = _clean_subject_label(raw_subj, exam_t)
            topic_key = str(
                getattr(it, "topic_code", None) or getattr(it, "topic_id", "") or ""
            )
            last5_vals = get_topic_last5_exam_errors(topic_key, db_path=DB_PATH)
            status_lbl, status_col, series_str = classify_last5_pattern(last5_vals)
            enriched.append((it, tr_subj, status_lbl, status_col, series_str))

        enriched.sort(
            key=lambda tpl: (
                -float(getattr(tpl[0], "priority_score", 0.0) or 0.0),
                tpl[1],
                str(getattr(tpl[0], "topic_name", "")),
            )
        )

        self._cached_exam_mode = mode
        self._cached_rows = enriched
        self._cached_at = now

        subjects = sorted({tpl[1] for tpl in enriched if tpl[1]})
        current_subj = self.subject_filter.get()
        menu_vals = ["Tüm Dersler"] + subjects
        self.subject_filter.configure(values=menu_vals)
        if current_subj not in menu_vals:
            self.subject_filter.set("Tüm Dersler")

        return enriched

    def _filtered_rows(self) -> list[tuple[object, str, str, str, str]]:
        selected_subj = self.subject_filter.get()
        selected_status = self.status_filter.get()
        query = self.search_entry.get().strip().lower()

        out: list[tuple[object, str, str, str, str]] = []
        for tpl in self._cached_rows:
            it, tr_subj, status_lbl, _col, _series = tpl
            t_name = str(getattr(it, "topic_name", "") or "")

            if selected_subj != "Tüm Dersler" and tr_subj != selected_subj:
                continue
            if selected_status != "Tümü" and status_lbl != selected_status:
                continue
            if query and (
                query not in t_name.lower() and query not in tr_subj.lower()
            ):
                continue
            out.append(tpl)
        return out

    def _on_filter_changed(self, reload_data: bool = False) -> None:
        self._visible_limit = PAGE_SIZE
        self.refresh(force=reload_data)

    def _on_show_more(self) -> None:
        self._visible_limit += PAGE_SIZE
        self._render_cards()

    def _open_details(self, item) -> None:
        if self._active_modal is not None and self._active_modal.winfo_exists():
            self._active_modal.destroy()
        self._active_modal = TopicDetailModal(self, item, db_path=DB_PATH)
        self._active_modal.focus()

    def _render_cards(self) -> None:
        for child in self.scroll_list.winfo_children():
            child.destroy()

        filtered = self._filtered_rows()
        total_cnt = len(filtered)
        shown = filtered[: self._visible_limit]

        self.summary_lbl.configure(
            text=(
                f"Gösterilen: {len(shown)} / {total_cnt} konu  |  "
                f"Ders: {self.subject_filter.get()}  |  "
                f"Durum: {self.status_filter.get()}"
            )
        )

        if not shown:
            ctk.CTkLabel(
                self.scroll_list,
                text="Seçili filtrelerle eşleşen konu bulunamadı.",
                font=ctk.CTkFont(size=13),
                text_color=TEXT_SECONDARY,
            ).grid(row=0, column=0, pady=28)
            return

        for idx, (item, tr_subj, status_lbl, status_col, series_str) in enumerate(
            shown
        ):
            t_name = str(getattr(item, "topic_name", "") or "Konu")
            avg5 = float(getattr(item, "avg5", 0.0) or 0.0)
            avg10 = float(getattr(item, "avg10", 0.0) or 0.0)
            prio = float(getattr(item, "priority_score", 0.0) or 0.0)

            card = ctk.CTkFrame(
                self.scroll_list,
                fg_color=CARD_DARK,
                border_width=1,
                border_color=BORDER_DARK,
                corner_radius=10,
            )
            card.grid(row=idx, column=0, sticky="ew", padx=6, pady=4)
            card.grid_columnconfigure(0, weight=1)

            top_row = ctk.CTkFrame(card, fg_color="transparent")
            top_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 2))
            top_row.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                top_row,
                text=f"{tr_subj} — {t_name}",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=TEXT_PRIMARY,
                anchor="w",
            ).grid(row=0, column=0, sticky="ew")

            ctk.CTkLabel(
                top_row,
                text=f"{status_lbl} ({series_str})",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=status_col,
            ).grid(row=0, column=1, padx=(8, 10))

            ctk.CTkButton(
                top_row,
                text="Detaylar",
                width=78,
                height=26,
                fg_color=PANEL_DARK,
                border_width=1,
                border_color=BORDER_DARK,
                hover_color="#1F2937",
                command=lambda it=item: self._open_details(it),
            ).grid(row=0, column=2)

            ctk.CTkLabel(
                card,
                text=(
                    f"Avg5: {avg5:.3f}  |  Avg10: {avg10:.3f}  |  "
                    f"Öncelik Skoru: {prio:.3f}"
                ),
                font=ctk.CTkFont(size=12),
                text_color=TEXT_SECONDARY,
                anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))

        if total_cnt > len(shown):
            ctk.CTkButton(
                self.scroll_list,
                text=f"Daha Fazla Göster ({total_cnt - len(shown)} konu daha)",
                height=34,
                fg_color=CARD_DARK,
                border_width=1,
                border_color=BORDER_DARK,
                command=self._on_show_more,
            ).grid(row=len(shown), column=0, pady=(8, 12))

    def refresh(self, force: bool = False) -> None:
        self._load_analyzed_rows(force=force)
        self._render_cards()