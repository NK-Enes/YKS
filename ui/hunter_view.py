# Dosya: ui/hunter_view.py
import customtkinter as ctk

from config import DB_PATH
from engine.admission_estimator import (
    CATEGORIES,
    add_custom_query,
    delete_custom_query,
    find_best_admissible_by_category,
    find_best_for_custom_queries,
)
from engine.hunter_rank_engine import (
    add_custom_study_log,
    evaluate_hunter_rank_view,
)
from engine.hunter_status_sync import apply_xp_delta, sync_and_get_hunter_status
from themes.theme import (
    ACCENT_BLUE,
    BORDER_DARK,
    CARD_DARK,
    PANEL_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class HunterView(ctk.CTkFrame):
    def __init__(self, master, app=None, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app = app

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_top_rank_card()
        self._build_bottom_split_panels()
        self.refresh()

    def _sync_hunter_status_widgets(self) -> dict:
        status = sync_and_get_hunter_status(db_path=DB_PATH)
        rank = str(status["rank"])
        level = int(status["level"])
        total_xp = float(status["total_xp"])
        xp_in_level = float(status["xp_in_level"])
        xp_for_next = float(status["xp_for_next_level"])
        progress = float(status["progress"])

        for attr_name in ("xp_label", "xp_lbl", "total_xp_lbl"):
            lbl = getattr(self, attr_name, None)
            if lbl is not None:
                lbl.configure(
                    text=f"Toplam XP: {total_xp:.2f}  ({xp_in_level:.2f} / {xp_for_next:.0f} LV XP)"
                )

        for attr_name in ("xp_bar", "level_progress_bar", "rank_progress_bar"):
            bar = getattr(self, attr_name, None)
            if bar is not None:
                bar.set(progress)

        self.rank_badge_lbl.configure(
            text=f"Rank {rank} • Lv.{level} • XP: {total_xp:.2f}"
        )
        return status

    def _build_top_rank_card(self) -> None:
        top_card = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        top_card.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 12))
        top_card.grid_columnconfigure(0, weight=0)
        top_card.grid_columnconfigure(1, weight=1)
        top_card.grid_columnconfigure(2, weight=0)

        rank_left = ctk.CTkFrame(top_card, fg_color="transparent")
        rank_left.grid(row=0, column=0, padx=(16, 14), pady=14, sticky="w")

        self.rank_label = ctk.CTkLabel(
            rank_left,
            text="RÜTBE E",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color="#A855F7",
            anchor="w",
        )
        self.rank_label.grid(row=0, column=0, sticky="w")

        self.rank_badge_lbl = ctk.CTkLabel(
            rank_left,
            text="Rank E • Lv.1 • XP: 0",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#C084FC",
            anchor="w",
        )
        self.rank_badge_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.progress_bar = ctk.CTkProgressBar(top_card, height=16)
        self.progress_bar.grid(row=0, column=1, padx=(0, 14), pady=18, sticky="ew")
        self.progress_bar.set(0.0)

        gate_box = ctk.CTkFrame(top_card, fg_color="transparent")
        gate_box.grid(row=0, column=2, padx=(0, 16), pady=18, sticky="e")

        self.req_nets_label = ctk.CTkLabel(
            gate_box,
            text="TYT: 50.0  |  AYT: 15.0",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        self.req_nets_label.grid(row=0, column=0, padx=(0, 8))

        self.lock_icon_label = ctk.CTkLabel(
            gate_box,
            text="🔒",
            font=ctk.CTkFont(size=18),
        )
        self.lock_icon_label.grid(row=0, column=1)

    def _build_bottom_split_panels(self) -> None:
        bottom_container = ctk.CTkFrame(self, fg_color="transparent")
        bottom_container.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 18))
        bottom_container.grid_columnconfigure(0, weight=1)
        bottom_container.grid_columnconfigure(1, weight=1)
        bottom_container.grid_rowconfigure(0, weight=1)

        # Sol Panel: Güncel Durum — Nereyi Kazanır + Özel Bölüm Aramaları
        left_panel = ctk.CTkFrame(
            bottom_container,
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left_panel.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            left_panel,
            text="GÜNCEL DURUM — NEREYİ KAZANIR (EN YÜKSEK)",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))

        self.category_match_labels: dict[str, ctk.CTkLabel] = {}
        for idx, cat_name in enumerate(CATEGORIES, start=1):
            row_card = ctk.CTkFrame(
                left_panel,
                fg_color=CARD_DARK,
                border_width=1,
                border_color=BORDER_DARK,
                corner_radius=8,
            )
            row_card.grid(row=idx, column=0, sticky="ew", padx=14, pady=4)
            row_card.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                row_card,
                text=f"{idx}. {cat_name}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=ACCENT_BLUE,
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 1))

            val_lbl = ctk.CTkLabel(
                row_card,
                text="—",
                font=ctk.CTkFont(size=12),
                text_color=TEXT_PRIMARY,
                anchor="w",
            )
            val_lbl.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))
            self.category_match_labels[cat_name] = val_lbl

        custom_add_row = ctk.CTkFrame(left_panel, fg_color="transparent")
        custom_add_row.grid(
            row=len(CATEGORIES) + 1, column=0, sticky="ew", padx=14, pady=(10, 4)
        )
        custom_add_row.grid_columnconfigure(0, weight=1)

        self.custom_query_entry = ctk.CTkEntry(
            custom_add_row,
            placeholder_text="Bölüm yaz (ör. Endüstri, Mimarlık)...",
            height=30,
        )
        self.custom_query_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.custom_query_entry.bind("<Return>", lambda _e: self._on_add_custom_query())

        ctk.CTkButton(
            custom_add_row,
            text="Ekle",
            width=64,
            height=30,
            fg_color=ACCENT_BLUE,
            command=self._on_add_custom_query,
        ).grid(row=0, column=1)

        self.custom_queries_container = ctk.CTkFrame(left_panel, fg_color="transparent")
        self.custom_queries_container.grid(
            row=len(CATEGORIES) + 2, column=0, sticky="ew", padx=14, pady=(2, 12)
        )
        self.custom_queries_container.grid_columnconfigure(0, weight=1)

        # Sağ Panel: Kendi Çalışma Girişi
        right_panel = ctk.CTkFrame(
            bottom_container,
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right_panel.grid_columnconfigure(0, weight=1)
        right_panel.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(
            right_panel,
            text="KENDİ ÇALIŞMA GİRİŞİ",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))

        form_row = ctk.CTkFrame(right_panel, fg_color="transparent")
        form_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        form_row.grid_columnconfigure(2, weight=1)

        self.minutes_entry = ctk.CTkEntry(
            form_row,
            placeholder_text="Dk (ör. 60)",
            width=85,
            height=34,
        )
        self.minutes_entry.grid(row=0, column=0, padx=(0, 8))

        self.subject_menu = ctk.CTkOptionMenu(
            form_row,
            values=["MAT", "TYT", "AYT", "FİZİK", "KİMYA", "BİYOLOJİ", "TÜRKÇE"],
            width=105,
            height=34,
        )
        self.subject_menu.grid(row=0, column=1, padx=(0, 8))

        self.note_entry = ctk.CTkEntry(
            form_row,
            placeholder_text="ör. 60 dk MAT konu çalıştım",
            height=34,
        )
        self.note_entry.grid(row=0, column=2, sticky="ew")

        btn_row = ctk.CTkFrame(right_panel, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 10))
        btn_row.grid_columnconfigure(0, weight=1)

        self.study_feedback_lbl = ctk.CTkLabel(
            btn_row,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="#4ADE80",
            anchor="w",
        )
        self.study_feedback_lbl.grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            btn_row,
            text="Çalışma Ekle",
            width=120,
            height=34,
            fg_color=ACCENT_BLUE,
            command=self._on_add_study,
        ).grid(row=0, column=1)

        self.study_history_box = ctk.CTkTextbox(
            right_panel,
            fg_color=CARD_DARK,
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12),
            state="disabled",
        )
        self.study_history_box.grid(row=3, column=0, sticky="nsew", padx=14, pady=(0, 14))

    def _notify_related_views(self) -> None:
        if self.app is not None and hasattr(self.app, "_frames"):
            for key in ("dashboard", "quest"):
                view = self.app._frames.get(key)
                if view is not None and view is not self and hasattr(view, "refresh"):
                    view.refresh()

    def _on_add_study(self) -> None:
        raw_min = self.minutes_entry.get().strip().replace(",", ".")
        note_text = self.note_entry.get().strip()

        minutes_val = 0
        try:
            parsed = float(raw_min) if raw_min else 0.0
            if parsed > 0:
                minutes_val = int(round(parsed))
        except ValueError:
            minutes_val = 0

        if minutes_val <= 0:
            for token in note_text.replace(",", " ").split():
                if token.isdigit():
                    minutes_val = int(token)
                    break

        if minutes_val <= 0:
            minutes_val = 60

        subj = self.subject_menu.get()
        final_note = note_text or f"{minutes_val} dk {subj} çalışıldı"

        xp_added = add_custom_study_log(
            minutes=minutes_val,
            subject=subj,
            note=final_note,
            db_path=DB_PATH,
        )
        # add_custom_study_log içinde apply_xp_delta çağrılır; burada güncel durumu okuyoruz
        status = sync_and_get_hunter_status(db_path=DB_PATH)
        if float(status.get("total_xp", 0.0)) == 0.0 and xp_added > 0:
            status = apply_xp_delta(0.0, db_path=DB_PATH)

        self.minutes_entry.delete(0, "end")
        self.note_entry.delete(0, "end")
        self.study_feedback_lbl.configure(
            text=(
                f"Kaydedildi ({minutes_val} dk): +{xp_added:.2f} XP  |  "
                f"Toplam: {float(status['total_xp']):.2f} XP (Rank {status['rank']})"
            )
        )
        self._notify_related_views()
        self.refresh()

    def _on_add_custom_query(self) -> None:
        txt = self.custom_query_entry.get().strip()
        if not txt:
            return
        add_custom_query(txt, db_path=DB_PATH)
        self.custom_query_entry.delete(0, "end")
        self.refresh()

    def _on_delete_custom_query(self, query_id: int) -> None:
        delete_custom_query(query_id, db_path=DB_PATH)
        self.refresh()

    def _render_custom_query_rows(self) -> None:
        for child in self.custom_queries_container.winfo_children():
            child.destroy()

        items = find_best_for_custom_queries(db_path=DB_PATH)
        for r_idx, item in enumerate(items):
            row_card = ctk.CTkFrame(
                self.custom_queries_container,
                fg_color=CARD_DARK,
                border_width=1,
                border_color=BORDER_DARK,
                corner_radius=8,
            )
            row_card.grid(row=r_idx, column=0, sticky="ew", pady=3)
            row_card.grid_columnconfigure(0, weight=1)

            header = ctk.CTkFrame(row_card, fg_color="transparent")
            header.grid(row=0, column=0, sticky="ew", padx=10, pady=(5, 1))
            header.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                header,
                text=item["query_text"],
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=ACCENT_BLUE,
                anchor="w",
            ).grid(row=0, column=0, sticky="ew")

            ctk.CTkButton(
                header,
                text="✕",
                width=24,
                height=22,
                fg_color="transparent",
                text_color=TEXT_SECONDARY,
                command=lambda qid=item["id"]: self._on_delete_custom_query(qid),
            ).grid(row=0, column=1)

            has_score = item["matched_score"] is not None
            desc = (
                f"{item['matched_title']}  ({item['matched_score']:.2f})"
                if has_score
                else item["matched_title"]
            )
            ctk.CTkLabel(
                row_card,
                text=desc,
                font=ctk.CTkFont(size=12),
                text_color="#4ADE80" if has_score else TEXT_SECONDARY,
                anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))

    def refresh(self) -> None:
        status = self._sync_hunter_status_widgets()
        state = evaluate_hunter_rank_view(db_path=DB_PATH)

        self.rank_label.configure(text=state.current_tier.title)
        self.rank_badge_lbl.configure(
            text=f"Rank {status['rank']} • Lv.{status['level']} • XP: {float(status['total_xp']):.2f}"
        )
        self.progress_bar.set(state.bar_ratio)

        self.req_nets_label.configure(
            text=(
                f"TYT: {state.required_tyt_net:.0f}  |  AYT:"
                f" {state.required_ayt_net:.0f}"
            ),
            text_color="#4ADE80" if state.unlocked else TEXT_PRIMARY,
        )
        self.lock_icon_label.configure(text="🔓" if state.unlocked else "🔒")

        self.study_history_box.configure(state="normal")
        self.study_history_box.delete("1.0", "end")
        if state.recent_study_entries:
            self.study_history_box.insert("1.0", "\n".join(state.recent_study_entries))
        self.study_history_box.configure(state="disabled")

        matches = find_best_admissible_by_category(db_path=DB_PATH)
        for m in matches:
            lbl = self.category_match_labels.get(m.category_name)
            if lbl is None:
                continue
            if m.matched_score is not None:
                lbl.configure(
                    text=f"{m.matched_title}  ({m.matched_score:.2f})",
                    text_color="#4ADE80",
                )
            else:
                lbl.configure(
                    text=m.matched_title,
                    text_color=TEXT_SECONDARY,
                )
        self._render_custom_query_rows()