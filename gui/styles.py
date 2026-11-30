"""Tema escuro e estilos ttk."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

COLORS = {
    "bg": "#14161c",
    "panel": "#1d2029",
    "panel_alt": "#272b38",
    "border": "#343a4d",
    "text": "#e6e8ee",
    "muted": "#9aa0b4",
    "accent": "#ff9f1c",
    "green": "#3ecf6e",
    "red": "#ef4b4b",
    "amber": "#f5b335",
    "blue": "#4c9aff",
    "gray": "#6b7185",
}
FONT = "Segoe UI"


def apply_style(root: tk.Misc) -> ttk.Style:
    """Aplica o tema escuro a toda a aplicação."""
    c = COLORS
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=c["bg"])
    root.option_add("*Font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.background", c["panel_alt"])
    root.option_add("*TCombobox*Listbox.foreground", c["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#000000")

    style.configure(".", background=c["bg"], foreground=c["text"], fieldbackground=c["panel_alt"],
                    bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"],
                    troughcolor=c["panel_alt"], font=(FONT, 10))
    style.configure("TFrame", background=c["bg"])
    style.configure("Card.TFrame", background=c["panel"])
    style.configure("TLabel", background=c["bg"], foreground=c["text"])
    style.configure("Card.TLabel", background=c["panel"], foreground=c["text"])
    style.configure("Muted.TLabel", background=c["panel"], foreground=c["muted"], font=(FONT, 9))
    style.configure("Title.TLabel", background=c["bg"], foreground=c["text"], font=(FONT, 18, "bold"))
    style.configure("Subtitle.TLabel", background=c["bg"], foreground=c["muted"], font=(FONT, 10))
    style.configure("Section.TLabel", background=c["panel"], foreground=c["accent"],
                    font=(FONT, 10, "bold"))
    style.configure("Value.TLabel", background=c["panel"], foreground=c["text"], font=(FONT, 10, "bold"))
    style.configure("Warn.TLabel", background=c["bg"], foreground=c["amber"], font=(FONT, 10, "bold"))
    style.configure("Error.TLabel", background=c["bg"], foreground=c["red"], font=(FONT, 10, "bold"))

    style.configure("TButton", background=c["panel_alt"], foreground=c["text"], padding=(12, 7),
                    borderwidth=0, focusthickness=0, relief="flat")
    style.map("TButton", background=[("active", c["border"]), ("disabled", c["panel"])],
              foreground=[("disabled", c["gray"])])
    style.configure("Accent.TButton", background=c["accent"], foreground="#000000", padding=(12, 7))
    style.map("Accent.TButton", background=[("active", "#ffb54d"), ("disabled", c["panel_alt"])],
              foreground=[("disabled", c["gray"])])
    style.configure("Danger.TButton", background="#7a2a2a", foreground=c["text"])
    style.map("Danger.TButton", background=[("active", c["red"])])

    style.configure("TCheckbutton", background=c["panel"], foreground=c["text"])
    style.map("TCheckbutton", background=[("active", c["panel"])])
    style.configure("Plain.TCheckbutton", background=c["bg"], foreground=c["text"])
    style.map("Plain.TCheckbutton", background=[("active", c["bg"])])
    style.configure("TNotebook", background=c["bg"], borderwidth=0)
    style.configure("TNotebook.Tab", background=c["panel_alt"], foreground=c["muted"], padding=(14, 6))
    style.map("TNotebook.Tab", background=[("selected", c["panel"])],
              foreground=[("selected", c["accent"])])
    style.configure("TEntry", fieldbackground=c["panel_alt"], foreground=c["text"], insertcolor=c["text"])
    style.configure("TSpinbox", fieldbackground=c["panel_alt"], foreground=c["text"],
                    arrowcolor=c["text"], insertcolor=c["text"])
    style.configure("TCombobox", fieldbackground=c["panel_alt"], foreground=c["text"],
                    arrowcolor=c["text"], background=c["panel_alt"])
    style.configure("Horizontal.TScale", background=c["panel"])
    style.configure("Horizontal.TProgressbar", background=c["accent"], troughcolor=c["panel_alt"])
    return style
