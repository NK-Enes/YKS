# Dosya: ui/quest_view.py
from datetime import date
import customtkinter as ctk

from config import DB_PATH
from engine.hunter_status_sync import apply_xp_delta
from engine.quest_engine import (
    advance_quest_progress,
    generate_daily_quests,
    get_quest_day_stats,
)
from themes.theme import (
    ACCENT_BLUE,
    BORDER_DARK,
    CARD_DARK,
    PANEL_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class QuestView(ctk.CTkFrame):
    def __init__(self, master, app=None, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app = app
        self.today_str = getattr(app, "today_str", None) or date.today().isoformat()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_header()
        self._build_summary_strip()
        self._build_quest_list()

        self._sync_and_render(force=False)

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 6))
        header.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            header,
            text="DAILY QUESTS — GÜNLÜK GÖREVLER",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        title.grid(row=0, column=0, sticky="w")

        subtitle = ctk.CTkLabel(
            header,
            text="Son 5 denemedeki zayıf ders ve eksik konulara göre kişiselleştirilmiş görevler",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_SECONDARY,
            anchor="w",
        )
        subtitle.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.sync_btn = ctk.CTkButton(
            header,
            text="Görevleri Üret / Senkronize Et",
            height=36,
            fg_color=ACCENT_BLUE,
            hover_color="#2563EB",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._sync_and_render(force=True),
        )
        self.sync_btn.grid(row=0, column=1, rowspan=2, sticky="e")

    def _build_summary_strip(self) -> None:
        strip = ctk.CTkFrame(
            self,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        strip.grid(row=1, column=0, sticky="ew", padx=20, pady=(4, 12))
        strip.grid_columnconfigure((0, 1, 2), weight=1)

        self.completed_lbl = ctk.CTkLabel(
            strip,
            text="Tamamlanan: 0 / 0",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        self.completed_lbl.grid(row=0, column=0, pady=10, padx=12, sticky="w")

        self.daily_xp_lbl = ctk.CTkLabel(
            strip,
            text="Bugünkü XP: 0.0 / 10 XP",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#4ADE80",
        )
        self.daily_xp_lbl.grid(row=0, column=1, pady=10, padx=12)

        self.status_banner_lbl = ctk.CTkLabel(
            strip,
            text="Hazır",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_SECONDARY,
        )
        self.status_banner_lbl.grid(row=0, column=2, pady=10, padx=12, sticky="e")

    def _build_quest_list(self) -> None:
        self.scroll_container = ctk.CTkScrollableFrame(
            self,
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=12,
        )
        self.scroll_container.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 18))
        self.scroll_container.grid_columnconfigure(0, weight=1)

    def _sync_and_render(self, force: bool = False) -> None:
        quests = generate_daily_quests(
            quest_date=self.today_str,
            daily_question_goal=40,
            force_regenerate=force,
            db_path=DB_PATH,
        )
        self._render_quests(quests)

    def _notify_related_views(self) -> None:
        if self.app is not None and hasattr(self.app, "_frames"):
            for key in ("dashboard", "hunter"):
                view = self.app._frames.get(key)
                if view is not None and view is not self and hasattr(view, "refresh"):
                    view.refresh()

    def _advance(self, quest_id: int, increment_by: int) -> None:
        if increment_by <= 0:
            return
        res = advance_quest_progress(
            quest_id=quest_id,
            increment_by=increment_by,
            db_path=DB_PATH,
        )
        xp_res = res.get("xp_result")
        if xp_res:
            awarded = float(xp_res.get("awarded_xp") or 0.0)
            daily_tot = float(xp_res.get("daily_total") or 0.0)
            status_after = None
            if awarded > 0:
                status_after = apply_xp_delta(awarded, db_path=DB_PATH)
                self._notify_related_views()

            total_xp_txt = (
                f" | Toplam XP: {float(status_after['total_xp']):.0f} (Rank {status_after['rank']})"
                if status_after is not None
                else ""
            )
            self.status_banner_lbl.configure(
                text=f"Görev tamamlandı! +{awarded:.1f} XP (Günlük: {daily_tot:.1f}/10){total_xp_txt}",
                text_color="#4ADE80" if awarded > 0 else "#FBBF24",
            )
        self.refresh()

    def _render_quests(self, quests: list[dict]) -> None:
        for child in self.scroll_container.winfo_children():
            child.destroy()

        stats = get_quest_day_stats(quest_date=self.today_str, db_path=DB_PATH)
        self.completed_lbl.configure(
            text=f"Tamamlanan: {stats['completed']} / {stats['total']}"
        )
        self.daily_xp_lbl.configure(
            text=f"Bugünkü XP: {stats['daily_xp']:.1f} / {stats['daily_cap']:.0f} XP"
        )

        if not quests:
            ctk.CTkLabel(
                self.scroll_container,
                text="Bugün için görev bulunmuyor. 'Görevleri Üret / Senkronize Et' butonuna basabilirsin.",
                font=ctk.CTkFont(size=13),
                text_color=TEXT_SECONDARY,
            ).grid(row=0, column=0, pady=32)
            return

        for idx, q in enumerate(quests):
            qid = int(q["id"])
            title = str(q.get("title") or "Görev")
            current_cnt = int(q.get("current_count") or 0)
            target_cnt = max(1, int(q.get("target_count") or 1))
            unit_raw = str(q.get("unit") or "question")
            unit_tr = "soru" if unit_raw == "question" else "dk"
            is_completed = int(q.get("is_completed") or 0) == 1
            is_carryover = int(q.get("is_carryover") or 0) == 1
            xp_reward = int(q.get("xp_reward") or 1)
            remaining = max(0, target_cnt - current_cnt)
            ratio = min(1.0, max(0.0, current_cnt / target_cnt))

            border_col = "#22C55E" if is_completed else BORDER_DARK
            card = ctk.CTkFrame(
                self.scroll_container,
                fg_color=CARD_DARK,
                border_width=1,
                border_color=border_col,
                corner_radius=10,
            )
            card.grid(row=idx, column=0, sticky="ew", padx=8, pady=6)
            card.grid_columnconfigure(0, weight=1)

            top_row = ctk.CTkFrame(card, fg_color="transparent")
            top_row.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
            top_row.grid_columnconfigure(0, weight=1)

            display_title = f"{title}  [DEVİR]" if is_carryover else title
            ctk.CTkLabel(
                top_row,
                text=display_title,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=TEXT_PRIMARY,
                anchor="w",
            ).grid(row=0, column=0, sticky="ew")

            badge_text = (
                f"TAMAMLANDI  |  +{xp_reward} XP"
                if is_completed
                else f"AKTİF  |  +{xp_reward} XP"
            )
            badge_color = "#4ADE80" if is_completed else ACCENT_BLUE
            ctk.CTkLabel(
                top_row,
                text=badge_text,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=badge_color,
                anchor="e",
            ).grid(row=0, column=1, padx=(12, 0))

            mid_row = ctk.CTkFrame(card, fg_color="transparent")
            mid_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 12))
            mid_row.grid_columnconfigure(0, weight=1)

            progress_sub = ctk.CTkFrame(mid_row, fg_color="transparent")
            progress_sub.grid(row=0, column=0, sticky="ew", padx=(0, 12))
            progress_sub.grid_columnconfigure(0, weight=1)

            bar = ctk.CTkProgressBar(progress_sub, height=10)
            bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
            bar.set(ratio)

            ctk.CTkLabel(
                progress_sub,
                text=f"İlerleme: {current_cnt} / {target_cnt} {unit_tr}  (%{ratio * 100:.0f})",
                font=ctk.CTkFont(size=12),
                text_color=TEXT_SECONDARY,
                anchor="w",
            ).grid(row=1, column=0, sticky="w")

            if not is_completed:
                step_inc = min(10, remaining) if unit_raw == "question" else min(15, remaining)
                ctk.CTkButton(
                    mid_row,
                    text=f"+{step_inc} {unit_tr}",
                    width=76,
                    height=30,
                    fg_color=PANEL_DARK,
                    border_width=1,
                    border_color=BORDER_DARK,
                    hover_color="#1F2937",
                    command=lambda q_id=qid, inc=step_inc: self._advance(q_id, inc),
                ).grid(row=0, column=1, padx=(0, 6))

                ctk.CTkButton(
                    mid_row,
                    text="Tamamla",
                    width=84,
                    height=30,
                    fg_color="#16A34A",
                    hover_color="#15803D",
                    font=ctk.CTkFont(size=12, weight="bold"),
                    command=lambda q_id=qid, rem=remaining: self._advance(q_id, rem),
                ).grid(row=0, column=2)

    def refresh(self) -> None:
        quests = generate_daily_quests(
            quest_date=self.today_str,
            daily_question_goal=40,
            force_regenerate=False,
            db_path=DB_PATH,
        )
        self._render_quests(quests)