import customtkinter as ctk

# Solo Leveling / Dark System Palette
BG_DARK = "#0B0F19"
PANEL_DARK = "#121826"
CARD_DARK = "#182235"
BORDER_DARK = "#26354F"

ACCENT_BLUE = "#38BDF8"
ACCENT_PURPLE = "#A855F7"
ACCENT_GREEN = "#22C55E"
ACCENT_AMBER = "#F59E0B"
ACCENT_RED = "#EF4444"

TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"


def apply_theme() -> None:
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")