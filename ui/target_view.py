# Dosya: ui/target_view.py
import customtkinter as ctk
from data.target_metrics import compute_avg_distances
from config import DB_PATH
from db.repositories.target_repository import (
    delete_target_program,
    load_saved_target_programs,
    save_target_program,
)
from engine.target_analyzer import get_avg_nets_for_exam_type
from themes.theme import (
    ACCENT_BLUE,
    BORDER_DARK,
    CARD_DARK,
    PANEL_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from data.yks_catalog import YksCatalog, YksProgram


class TargetView(ctk.CTkFrame):

  def __init__(self, master, app=None, **kwargs) -> None:
      super().__init__(master, fg_color="transparent", **kwargs)
      self.app = app
      self.catalog = YksCatalog("data/yks_data.json")
      self.selected_targets: list[YksProgram] = load_saved_target_programs(
          self.catalog, db_path=DB_PATH
      )
      self._option_map: dict[str, YksProgram] = {}

      self.grid_columnconfigure(0, weight=1)
      self.grid_rowconfigure(2, weight=1)

      self._build_header()
      self._build_search_panel()
      self._build_list_panel()

      self._on_search_changed()
      self.refresh()

  def _fetch_averages(self) -> tuple[float, float]:
    """Avg5 ve Avg10 değerlerini mevcut uygulama/view yapısından alır."""
    avg5 = 0.0
    avg10 = 0.0

    if self.app is not None and hasattr(self.app, "_frames"):
      topic_view = self.app._frames.get("topic")
      if topic_view is not None:
        for attr in ("avg5", "current_avg5", "avg5_score"):
          if hasattr(topic_view, attr):
            val = getattr(topic_view, attr)
            avg5 = float(val() if callable(val) else (val or 0.0))
            break
        for attr in ("avg10", "current_avg10", "avg10_score"):
          if hasattr(topic_view, attr):
            val = getattr(topic_view, attr)
            avg10 = float(val() if callable(val) else (val or 0.0))
            break

    return avg5, avg10

  def _build_header(self) -> None:
    header = ctk.CTkFrame(self, fg_color="transparent")
    header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
    header.grid_columnconfigure(0, weight=1)

    title = ctk.CTkLabel(
        header,
        text="HEDEF ANALİZİ & AVG 5 / AVG 10 UZAKLIK",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color=TEXT_PRIMARY,
        anchor="w",
    )
    title.grid(row=0, column=0, sticky="w")

    subtitle = ctk.CTkLabel(
        header,
        text=(
            "data/yks_data.json üzerinden arama yap (ör. istanbul); hedeflerin"
            " Avg 5 ve Avg 10 ortalamalarına uzaklığını gör."
        ),
        font=ctk.CTkFont(size=12),
        text_color=TEXT_SECONDARY,
        anchor="w",
    )
    subtitle.grid(row=1, column=0, sticky="w", pady=(2, 0))

  def _build_search_panel(self) -> None:
    box = ctk.CTkFrame(
        self,
        fg_color=CARD_DARK,
        border_width=1,
        border_color=BORDER_DARK,
        corner_radius=10,
    )
    box.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 12))
    box.grid_columnconfigure(0, weight=1)

    top_row = ctk.CTkFrame(box, fg_color="transparent")
    top_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 8))
    top_row.grid_columnconfigure(0, weight=1)

    self.search_entry = ctk.CTkEntry(
        top_row,
        placeholder_text="Üniversite / Bölüm ara (ör. istanbul)...",
        height=36,
    )
    self.search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
    self.search_entry.bind("<KeyRelease>", self._on_search_changed)

    self.add_button = ctk.CTkButton(
        top_row,
        text="Hedef Ekle",
        height=36,
        width=120,
        fg_color=ACCENT_BLUE,
        command=self._on_add_target,
    )
    self.add_button.grid(row=0, column=1)

    bottom_row = ctk.CTkFrame(box, fg_color="transparent")
    bottom_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
    bottom_row.grid_columnconfigure(0, weight=1)

    self.program_selector = ctk.CTkOptionMenu(
        bottom_row,
        values=["Eşleşen kayıt bulunamadı"],
        height=34,
    )
    self.program_selector.grid(row=0, column=0, sticky="ew", padx=(0, 10))

    self.result_count_lbl = ctk.CTkLabel(
        bottom_row,
        text="0 sonuç",
        text_color=TEXT_SECONDARY,
        font=ctk.CTkFont(size=12),
    )
    self.result_count_lbl.grid(row=0, column=1)

  def _build_list_panel(self) -> None:
    self.scroll_list = ctk.CTkScrollableFrame(
        self,
        fg_color=PANEL_DARK,
        border_width=1,
        border_color=BORDER_DARK,
        corner_radius=10,
    )
    self.scroll_list.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 18))
    self.scroll_list.grid_columnconfigure(0, weight=1)

  def _on_search_changed(self, _event=None) -> None:
    matches = self.catalog.search(self.search_entry.get(), limit=20)
    self._option_map.clear()
    labels: list[str] = []

    for prog in matches:
      label = (
          f"{prog.uni_bolum_label} | Min: {prog.en_kucuk_puan:.2f} | Avg:"
          f" {prog.avg_puan:.2f} (#{prog.program_kodu})"
      )
      self._option_map[label] = prog
      labels.append(label)

    if not labels:
      labels = ["Eşleşen kayıt bulunamadı"]

    self.program_selector.configure(values=labels)
    self.program_selector.set(labels[0])
    self.result_count_lbl.configure(text=f"{len(matches)} sonuç")

  def _on_add_target(self) -> None:
      prog = self._option_map.get(self.program_selector.get())
      if prog is None:
          return
      if any(
              p.program_kodu == prog.program_kodu
              and p.uni_bolum_label == prog.uni_bolum_label
              for p in self.selected_targets
      ):
          return

      save_target_program(prog, db_path=DB_PATH)
      self.selected_targets = load_saved_target_programs(
          self.catalog, db_path=DB_PATH
      )
      self.refresh()

  def _on_remove_target(self, target: YksProgram) -> None:
      delete_target_program(target, db_path=DB_PATH)
      self.selected_targets = load_saved_target_programs(
          self.catalog, db_path=DB_PATH
      )
      self.refresh()

  def refresh(self) -> None:
      for child in self.scroll_list.winfo_children():
          child.destroy()

      if not self.selected_targets:
          empty_lbl = ctk.CTkLabel(
              self.scroll_list,
              text=(
                  "Henüz hedef eklenmedi. Arama kutusuna 'istanbul' gibi bir ifade"
                  " yazıp program seçerek ekleyebilirsin."
              ),
              text_color=TEXT_SECONDARY,
              font=ctk.CTkFont(size=13),
          )
          empty_lbl.grid(row=0, column=0, pady=28)
          return

      for idx, prog in enumerate(self.selected_targets):
          target_exam_type = getattr(prog, "exam_type", None) or "TYT"
          avg5_net, avg10_net = get_avg_nets_for_exam_type(
              target_exam_type, db_path=DB_PATH
          )
          dist = compute_avg_distances(
              target_puan=prog.en_kucuk_puan,
              avg5=avg5_net,
              avg10=avg10_net,
          )

          card = ctk.CTkFrame(
              self.scroll_list,
              fg_color=CARD_DARK,
              border_width=1,
              border_color=BORDER_DARK,
              corner_radius=8,
          )
          card.grid(row=idx, column=0, sticky="ew", padx=6, pady=6)
          card.grid_columnconfigure(0, weight=1)

          # 1. Satır: Üniversite adı (bir punto büyük) + Sil butonu
          top = ctk.CTkFrame(card, fg_color="transparent")
          top.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 2))
          top.grid_columnconfigure(0, weight=1)

          uni_title = prog.universite_adi or prog.uni_bolum_label
          ctk.CTkLabel(
              top,
              text=uni_title,
              font=ctk.CTkFont(size=14, weight="bold"),
              text_color=TEXT_PRIMARY,
              anchor="w",
          ).grid(row=0, column=0, sticky="ew")

          ctk.CTkButton(
              top,
              text="Sil",
              width=56,
              height=26,
              command=lambda p=prog: self._on_remove_target(p),
          ).grid(row=0, column=1, padx=(10, 0))

          # 2. Satır: Bölüm ve Hedef Puan
          mid = ctk.CTkFrame(card, fg_color="transparent")
          mid.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))
          mid.grid_columnconfigure(0, weight=1)

          bolum_text = prog.bolum or prog.uni_bolum_label
          ctk.CTkLabel(
              mid,
              text=f"Bölüm: {bolum_text}   |   Hedef Puan: {prog.en_kucuk_puan:.2f}",
              font=ctk.CTkFont(size=12),
              text_color=TEXT_SECONDARY,
              anchor="w",
          ).grid(row=0, column=0, sticky="ew")

          # 3. Satır: AVG 5 ve AVG 10 uzaklıkları
          bottom = ctk.CTkFrame(card, fg_color="transparent")
          bottom.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 10))

          ctk.CTkLabel(
              bottom,
              text=f"AVG 5 ({avg5_net:.2f}): {dist.text_avg5}",
              font=ctk.CTkFont(size=12, weight="bold"),
              text_color="#4ADE80" if dist.diff_avg5 >= 0 else "#F87171",
          ).grid(row=0, column=0, padx=(0, 24), sticky="w")

          ctk.CTkLabel(
              bottom,
              text=f"AVG 10 ({avg10_net:.2f}): {dist.text_avg10}",
              font=ctk.CTkFont(size=12, weight="bold"),
              text_color="#4ADE80" if dist.diff_avg10 >= 0 else "#F87171",
          ).grid(row=0, column=1, sticky="w")