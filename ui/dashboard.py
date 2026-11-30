# Dosya: ui/dashboard.py
from pathlib import Path
import customtkinter as ctk

from config import DB_PATH
from db.database import get_connection
from engine.hunter_status_sync import sync_and_get_hunter_status
from engine.topic_analyzer import analyze_topics_for_exam_type
from engine.topic_history import (
    classify_last5_pattern,
    format_tr_subject,
    get_topic_last5_exam_errors,
)
from engine.yks_score_calculator import get_combined_yks_placement_scores
from themes.theme import (
    BORDER_DARK,
    CARD_DARK,
    PANEL_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

TYT_MAX_NET = 120.0
AYT_MAX_NET = 80.0


def _resolve_rank_and_level(total_xp: float) -> tuple[str, int, float]:
    """Toplam XP'ye göre (Rütbe, Seviye, Mevcut seviye içi 0..1 ilerleme) döner."""
    safe_xp = max(0.0, float(total_xp or 0.0))
    level = int(safe_xp // 25.0) + 1
    in_level_ratio = (safe_xp % 25.0) / 25.0

    if safe_xp >= 250:
        rank = "S"
    elif safe_xp >= 150:
        rank = "A"
    elif safe_xp >= 90:
        rank = "B"
    elif safe_xp >= 45:
        rank = "C"
    elif safe_xp >= 15:
        rank = "D"
    else:
        rank = "E"

    return rank, level, round(in_level_ratio, 4)


class DashboardView(ctk.CTkFrame):

    def __init__(self, master, app=None, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app = app
        self._chart_points: list[tuple[str, float]] = []

        self.rank_score_lbl: ctk.CTkLabel | None = None
        self.rank_sub_lbl: ctk.CTkLabel | None = None
        self.tyt_val_lbl: ctk.CTkLabel | None = None
        self.tyt_bar: ctk.CTkProgressBar | None = None
        self.ayt_val_lbl: ctk.CTkLabel | None = None
        self.ayt_bar: ctk.CTkProgressBar | None = None
        self.chart_mode_seg: ctk.CTkSegmentedButton | None = None
        self.net_canvas: ctk.CTkCanvas | None = None
        self.urgent_box: ctk.CTkTextbox | None = None
        self.last_exam_issues_box: ctk.CTkTextbox | None = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_header()
        self._build_top_section()
        self._build_bottom_section()

        self.refresh()

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 8))
        header.grid_columnconfigure(0, weight=1)

        title_lbl = ctk.CTkLabel(
            header,
            text="SYSTEM STATUS — DASHBOARD",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        title_lbl.grid(row=0, column=0, sticky="w")

        refresh_btn = ctk.CTkButton(
            header,
            text="Yenile",
            width=80,
            height=30,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            command=self.refresh,
        )
        refresh_btn.grid(row=0, column=1, sticky="e")

    def _build_top_section(self) -> None:
        top_grid = ctk.CTkFrame(self, fg_color="transparent")
        top_grid.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 12))
        top_grid.grid_columnconfigure(0, weight=4)
        top_grid.grid_columnconfigure(1, weight=3)
        top_grid.grid_columnconfigure(2, weight=3)

        # 1. Sol Kart: Rank + Tahmini YKS Puanı
        rank_card = ctk.CTkFrame(
            top_grid,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        rank_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        rank_card.grid_columnconfigure(0, weight=1)

        rank_head = ctk.CTkLabel(
            rank_card,
            text="AVCI RÜTBESİ & TAHMİNİ YKS",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=TEXT_SECONDARY,
            anchor="w",
        )
        rank_head.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 2))

        score_lbl = ctk.CTkLabel(
            rank_card,
            text="Rütbe E (Lv.1)  •  YKS: 0.00",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#C084FC",
            anchor="w",
        )
        score_lbl.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 2))
        self.rank_score_lbl = score_lbl

        sub_lbl = ctk.CTkLabel(
            rank_card,
            text="Toplam XP: 0  |  Avg5: 0.00  |  Avg10: 0.00",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_SECONDARY,
            anchor="w",
        )
        sub_lbl.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 10))
        self.rank_sub_lbl = sub_lbl

        # 2. Orta Kart: TYT (%100 Ölçek Barı)
        tyt_card = ctk.CTkFrame(
            top_grid,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        tyt_card.grid(row=0, column=1, sticky="nsew", padx=4)
        tyt_card.grid_columnconfigure(0, weight=1)

        tyt_head = ctk.CTkLabel(
            tyt_card,
            text="TYT ÖLÇEĞİ (MAX 120 NET)",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=TEXT_SECONDARY,
            anchor="w",
        )
        tyt_head.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 2))

        tyt_lbl = ctk.CTkLabel(
            tyt_card,
            text="0.00 Net  (%0.0)",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#38BDF8",
            anchor="w",
        )
        tyt_lbl.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 4))
        self.tyt_val_lbl = tyt_lbl

        tyt_pbar = ctk.CTkProgressBar(
            tyt_card, height=10, progress_color="#38BDF8"
        )
        tyt_pbar.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 12))
        tyt_pbar.set(0.0)
        self.tyt_bar = tyt_pbar

        # 3. Sağ Kart: AYT (%100 Ölçek Barı)
        ayt_card = ctk.CTkFrame(
            top_grid,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        ayt_card.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        ayt_card.grid_columnconfigure(0, weight=1)

        ayt_head = ctk.CTkLabel(
            ayt_card,
            text="AYT ÖLÇEĞİ (MAX 80 NET)",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=TEXT_SECONDARY,
            anchor="w",
        )
        ayt_head.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 2))

        ayt_lbl = ctk.CTkLabel(
            ayt_card,
            text="0.00 Net  (%0.0)",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#4ADE80",
            anchor="w",
        )
        ayt_lbl.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 4))
        self.ayt_val_lbl = ayt_lbl

        ayt_pbar = ctk.CTkProgressBar(
            ayt_card, height=10, progress_color="#4ADE80"
        )
        ayt_pbar.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 12))
        ayt_pbar.set(0.0)
        self.ayt_bar = ayt_pbar

    def _build_bottom_section(self) -> None:
        bottom_grid = ctk.CTkFrame(self, fg_color="transparent")
        bottom_grid.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 18))
        bottom_grid.grid_columnconfigure(0, weight=6)
        bottom_grid.grid_columnconfigure(1, weight=4)
        bottom_grid.grid_rowconfigure(0, weight=1)

        # Sol Alt: Genel TYT / AYT Seçimli Deneme Netleri Grafiği
        chart_panel = ctk.CTkFrame(
            bottom_grid,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        chart_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        chart_panel.grid_columnconfigure(0, weight=1)
        chart_panel.grid_rowconfigure(1, weight=1)

        chart_top = ctk.CTkFrame(chart_panel, fg_color="transparent")
        chart_top.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))
        chart_top.grid_columnconfigure(0, weight=1)

        chart_title = ctk.CTkLabel(
            chart_top,
            text="DENEMELERDEKİ NETLER GRAFİĞİ",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        chart_title.grid(row=0, column=0, sticky="w")

        mode_seg = ctk.CTkSegmentedButton(
            chart_top,
            values=["TYT", "AYT"],
            width=120,
            command=lambda _v: self._reload_net_chart(),
        )
        mode_seg.grid(row=0, column=1, sticky="e")
        mode_seg.set("TYT")
        self.chart_mode_seg = mode_seg

        canvas = ctk.CTkCanvas(
            chart_panel,
            bg=PANEL_DARK,
            highlightthickness=0,
        )
        canvas.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))
        canvas.bind("<Configure>", lambda _e: self._draw_net_chart())
        self.net_canvas = canvas

        # Sağ Alt: Aciliyet Uyarıları + Son Denemedeki Sorunlu Konular
        side_panel = ctk.CTkFrame(
            bottom_grid,
            fg_color=CARD_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            corner_radius=10,
        )
        side_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        side_panel.grid_columnconfigure(0, weight=1)
        side_panel.grid_rowconfigure(1, weight=1)
        side_panel.grid_rowconfigure(3, weight=1)

        urgent_head = ctk.CTkLabel(
            side_panel,
            text="ACİLİYET UYARILARI (KONULAR)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#F87171",
            anchor="w",
        )
        urgent_head.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))

        u_box = ctk.CTkTextbox(
            side_panel,
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            font=ctk.CTkFont(size=12),
        )
        u_box.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 8))
        u_box.configure(state="disabled")
        self.urgent_box = u_box

        issues_head = ctk.CTkLabel(
            side_panel,
            text="SON DENEMEDEKİ SORUNLU KONULAR",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#FBBF24",
            anchor="w",
        )
        issues_head.grid(row=2, column=0, sticky="ew", padx=14, pady=(4, 4))

        i_box = ctk.CTkTextbox(
            side_panel,
            fg_color=PANEL_DARK,
            border_width=1,
            border_color=BORDER_DARK,
            font=ctk.CTkFont(size=12),
        )
        i_box.grid(row=3, column=0, sticky="nsew", padx=14, pady=(0, 14))
        i_box.configure(state="disabled")
        self.last_exam_issues_box = i_box

    def _load_latest_nets(self, db_path: Path = DB_PATH) -> tuple[float, float]:
        latest_tyt = 0.0
        latest_ayt = 0.0
        with get_connection(db_path) as conn:
            t_row = conn.execute("""
                    SELECT total_net FROM exams
                    WHERE exam_type = 'TYT'
                    ORDER BY exam_date DESC, id DESC
                    LIMIT 1;
                    """).fetchone()
            a_row = conn.execute("""
                    SELECT total_net FROM exams
                    WHERE exam_type = 'AYT'
                    ORDER BY exam_date DESC, id DESC
                    LIMIT 1;
                    """).fetchone()
        if t_row and t_row[0] is not None:
            latest_tyt = float(t_row[0])
        if a_row and a_row[0] is not None:
            latest_ayt = float(a_row[0])
        return latest_tyt, latest_ayt

    def _reload_net_chart(self, db_path: Path = DB_PATH) -> None:
        mode = self.chart_mode_seg.get() if self.chart_mode_seg is not None else "TYT"
        points: list[tuple[str, float]] = []

        with get_connection(db_path) as conn:
            rows = conn.execute(
                """
                      SELECT exam_date, total_net
                      FROM exams
                      WHERE exam_type = ?
                      ORDER BY exam_date ASC, id ASC
                      LIMIT 10;
                      """,
                (mode,),
            ).fetchall()

        for idx, r in enumerate(rows, start=1):
            d_raw = str(r[0] or f"#{idx}")
            label = d_raw[5:] if len(d_raw) >= 10 else d_raw
            val = float(r[1] or 0.0)
            points.append((label, val))

        self._chart_points = points
        self._draw_net_chart()

    def _draw_net_chart(self) -> None:
        canvas = self.net_canvas
        if canvas is None:
            return
        canvas.delete("all")

        w = max(280, canvas.winfo_width())
        h = max(180, canvas.winfo_height())

        if not self._chart_points:
            canvas.create_text(
                w // 2,
                h // 2,
                text="Seçili tür için deneme kaydı bulunamadı.",
                fill="#94A3B8",
                font=("Segoe UI", 11),
            )
            return

        pad_l, pad_r, pad_t, pad_b = 46, 20, 24, 36
        plot_w = max(40, w - pad_l - pad_r)
        plot_h = max(40, h - pad_t - pad_b)

        current_mode = (
            self.chart_mode_seg.get() if self.chart_mode_seg is not None else "TYT"
        )
        max_scale = TYT_MAX_NET if current_mode == "TYT" else AYT_MAX_NET
        top_val = max(max(p[1] for p in self._chart_points) * 1.1, 10.0)
        top_val = min(max_scale, top_val)

        canvas.create_line(
            pad_l, pad_t, pad_l, pad_t + plot_h, fill="#475569", width=1
        )
        canvas.create_line(
            pad_l, pad_t + plot_h, pad_l + plot_w, pad_t + plot_h, fill="#475569", width=1
        )

        n = len(self._chart_points)
        coords: list[tuple[float, float, str, float]] = []
        for i, (lbl, val) in enumerate(self._chart_points):
            x = pad_l + (plot_w / 2.0 if n == 1 else (i / (n - 1)) * plot_w)
            ratio = max(0.0, min(1.0, val / top_val))
            y = pad_t + plot_h - (ratio * plot_h)
            coords.append((x, y, lbl, val))

        if len(coords) >= 2:
            flat_pts: list[float] = []
            for x, y, _l, _v in coords:
                flat_pts.extend([x, y])
            canvas.create_line(*flat_pts, fill="#38BDF8", width=2.5)

        for x, y, lbl, val in coords:
            r = 4.5
            canvas.create_oval(
                x - r,
                y - r,
                x + r,
                y + r,
                fill="#4ADE80",
                outline="#0F172A",
                width=1.5,
            )
            canvas.create_text(
                x,
                max(pad_t + 8, y - 11),
                text=f"{val:.1f}",
                fill="#E2E8F0",
                font=("Segoe UI", 9, "bold"),
            )
            canvas.create_text(
                x,
                pad_t + plot_h + 15,
                text=lbl,
                fill="#94A3B8",
                font=("Segoe UI", 9),
            )

    def _refresh_urgency_and_last_exam_issues(
            self, db_path: Path = DB_PATH
    ) -> None:
        if self.urgent_box is None or self.last_exam_issues_box is None:
            return

        all_items = analyze_topics_for_exam_type(
            "TYT", db_path=db_path
        ) + analyze_topics_for_exam_type("AYT", db_path=db_path)

        urgent_lines: list[str] = []
        for it in all_items:
            t_key = str(
                getattr(it, "topic_code", None) or getattr(it, "topic_id", "") or ""
            )
            last5 = get_topic_last5_exam_errors(t_key, db_path=db_path)
            status_lbl, _col, series_str = classify_last5_pattern(last5)
            if status_lbl in ("Acil", "Gerileyen"):
                tr_subj = format_tr_subject(
                    getattr(it, "subject", ""),
                    getattr(it, "exam_type", None),
                )
                t_name = str(getattr(it, "topic_name", "") or "Konu")
                urgent_lines.append(
                    f"• [{status_lbl}] {tr_subj} — {t_name} ({series_str})"
                )

        urgent_lines.sort(key=lambda s: (0 if "[Acil]" in s else 1, s))

        self.urgent_box.configure(state="normal")
        self.urgent_box.delete("1.0", "end")
        if urgent_lines:
            self.urgent_box.insert("1.0", "\n".join(urgent_lines[:12]))
        else:
            self.urgent_box.insert("1.0", "Acil veya gerileyen konu uyarısı bulunmuyor.")
        self.urgent_box.configure(state="disabled")

        issue_lines: list[str] = []
        with get_connection(db_path) as conn:
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table';"
                ).fetchall()
            }
            if "exam_mistakes" in tables:
                m_cols = {
                    r[1]
                    for r in conn.execute("PRAGMA table_info(exam_mistakes);").fetchall()
                }
                last_exam_row = conn.execute(
                    "SELECT MAX(exam_id) FROM exam_mistakes;"
                ).fetchone()
                last_exam_id = last_exam_row[0] if last_exam_row else None

                if last_exam_id is not None:
                    w_expr = (
                        "COALESCE(em.wrong_count, 0)" if "wrong_count" in m_cols else "0"
                    )
                    b_expr = (
                        "COALESCE(em.blank_count, 0)" if "blank_count" in m_cols else "0"
                    )
                    has_topics = "topics" in tables

                    if has_topics:
                        rows = conn.execute(
                            f"""
                                SELECT
                                    em.topic_id,
                                    COALESCE(t.subject, '') AS subject,
                                    COALESCE(t.topic_name, em.topic_id) AS topic_name,
                                    COALESCE(t.exam_type, '') AS exam_type,
                                    SUM({w_expr}) AS w_cnt,
                                    SUM({b_expr}) AS b_cnt
                                FROM exam_mistakes em
                                LEFT JOIN topics t ON t.id = em.topic_id
                                WHERE em.exam_id = ?
                                  AND ({w_expr} + {b_expr}) > 0
                                GROUP BY em.topic_id
                                ORDER BY (SUM({w_expr}) + SUM({b_expr})) DESC;
                                """,
                            (last_exam_id,),
                        ).fetchall()
                    else:
                        rows = conn.execute(
                            f"""
                                SELECT
                                    em.topic_id,
                                    '',
                                    em.topic_id,
                                    '',
                                    SUM({w_expr}) AS w_cnt,
                                    SUM({b_expr}) AS b_cnt
                                FROM exam_mistakes em
                                WHERE em.exam_id = ?
                                  AND ({w_expr} + {b_expr}) > 0
                                GROUP BY em.topic_id
                                ORDER BY (SUM({w_expr}) + SUM({b_expr})) DESC;
                                """,
                            (last_exam_id,),
                        ).fetchall()

                    for r in rows:
                        tr_s = format_tr_subject(str(r[1] or ""), str(r[3] or ""))
                        t_n = str(r[2] or r[0])
                        w_c = int(r[4] or 0)
                        b_c = int(r[5] or 0)
                        prefix = f"{tr_s} — " if tr_s else ""
                        issue_lines.append(f"• {prefix}{t_n}: {w_c}Y / {b_c}B")

        self.last_exam_issues_box.configure(state="normal")
        self.last_exam_issues_box.delete("1.0", "end")
        if issue_lines:
            self.last_exam_issues_box.insert("1.0", "\n".join(issue_lines))
        else:
            self.last_exam_issues_box.insert(
                "1.0", "Son denemede hatalı/boş konu kaydı yok."
            )
        self.last_exam_issues_box.configure(state="disabled")

    def refresh(self) -> None:
        if self.rank_score_lbl is None or self.rank_sub_lbl is None:
            return

        status = sync_and_get_hunter_status(db_path=DB_PATH)
        total_xp = float(status["total_xp"])
        rank = str(status["rank"])
        level = int(status["level"])
        _, _, _ratio = _resolve_rank_and_level(total_xp)
        scores = get_combined_yks_placement_scores(db_path=DB_PATH)
        yks_avg5 = float(scores["yks_avg5"])
        yks_avg10 = float(scores["yks_avg10"])

        self.rank_score_lbl.configure(
            text=f"Rütbe {rank} (Lv.{level})  •  YKS: {yks_avg5:.2f}"
        )
        self.rank_sub_lbl.configure(
            text=(
                f"Toplam XP: {total_xp:.0f}  |  Avg5: {yks_avg5:.2f}  |  Avg10:"
                f" {yks_avg10:.2f}"
            )
        )

        latest_tyt, latest_ayt = self._load_latest_nets(db_path=DB_PATH)
        tyt_pct = max(0.0, min(100.0, (latest_tyt / TYT_MAX_NET) * 100.0))
        ayt_pct = max(0.0, min(100.0, (latest_ayt / AYT_MAX_NET) * 100.0))

        if self.tyt_val_lbl is not None and self.tyt_bar is not None:
            self.tyt_val_lbl.configure(text=f"{latest_tyt:.2f} Net  (%{tyt_pct:.1f})")
            self.tyt_bar.set(tyt_pct / 100.0)

        if self.ayt_val_lbl is not None and self.ayt_bar is not None:
            self.ayt_val_lbl.configure(text=f"{latest_ayt:.2f} Net  (%{ayt_pct:.1f})")
            self.ayt_bar.set(ayt_pct / 100.0)

        self._reload_net_chart(db_path=DB_PATH)
        self._refresh_urgency_and_last_exam_issues(db_path=DB_PATH)