"""Общие элементы оформления интерфейса: палитра, кнопки, таблицы."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from tkinter import font as tkfont, ttk
from typing import Any, Callable, Sequence

# Единая палитра интерфейса.
BG = "#F3F6FA"
CARD = "#FFFFFF"
BORDER = "#DCE4ED"
HEADER = "#16324F"
TEXT = "#1F2D3D"
MUTED = "#64748B"
SOFT = "#E8EEF5"
ROW_ALT = "#F8FAFC"
PRIMARY = "#1F6F8B"
PRIMARY_ACTIVE = "#175A72"
SUCCESS = "#1B7F5A"
WARNING = "#C05621"

DIFFICULTY_COLORS = ("#4C956C", "#8AB17D", "#E9C46A", "#F4A261", "#D1495B")

# (key, заголовок, ширина в логических px, выравнивание, растягивать ли столбец)
ColumnSpec = tuple[str, str, int, str, bool]


def enable_dpi_awareness() -> None:
    """Делает интерфейс чётким на мониторах с масштабированием Windows."""

    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def format_signed(value: float, digits: int = 3) -> str:
    """Форматирует число со знаком, не выводя «-0.000» для почти нулевых значений."""

    if abs(value) < 0.5 * 10 ** (-digits):
        return f"{0:.{digits}f}"
    return f"{value:+.{digits}f}"


class UiBase:
    """Вспомогательные методы, общие для главного окна и вкладок.

    Класс не наследует Tk, а подмешивается к ``ExamApp``: методы используют
    ``self.px``, ``self.font_family`` и другие атрибуты, создаваемые в окне.
    """

    scale: float
    font_family: str
    chart_dpi: float

    def px(self, value: float) -> int:
        """Переводит логические пиксели (100 % масштаб) в пиксели текущего DPI."""

        return int(round(value * self.scale))

    def _pick_font_family(self) -> str:
        available = set(tkfont.families(self))
        for name in ("Segoe UI", "Arial", "DejaVu Sans", "Noto Sans"):
            if name in available:
                return name
        return str(tkfont.nametofont("TkDefaultFont").actual("family"))

    def _tk_button(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], Any],
        kind: str = "primary",
        **options: Any,
    ) -> tk.Button:
        """Создаёт плоскую кнопку в одной из палитр: primary / secondary / header."""

        palette = {
            "primary": (PRIMARY, PRIMARY_ACTIVE, "#FFFFFF"),
            "secondary": ("#E4ECF4", "#D3E0EC", "#1B3A57"),
            "header": ("#274C6E", "#35638E", "#FFFFFF"),
        }
        normal, active, foreground = palette.get(kind, palette["primary"])
        params: dict[str, Any] = {
            "bg": normal,
            "fg": foreground,
            "activebackground": active,
            "activeforeground": foreground,
            "disabledforeground": "#E2E8F0",
            "relief": "flat",
            "bd": 0,
            "padx": self.px(16),
            "pady": self.px(8),
            "font": (self.font_family, 10, "bold"),
            "cursor": "hand2",
            "highlightthickness": 0,
            "takefocus": True,
        }
        params.update(options)
        button = tk.Button(parent, text=text, command=command, **params)

        def on_enter(_event: tk.Event) -> None:
            if str(button.cget("state")) != "disabled":
                button.configure(bg=active)

        def on_leave(_event: tk.Event) -> None:
            button.configure(bg=normal)

        button.bind("<Enter>", on_enter)
        button.bind("<Leave>", on_leave)
        return button

    def _make_treeview(
        self,
        parent: tk.Misc,
        columns: Sequence[ColumnSpec],
        *,
        height: int = 10,
        selectmode: str = "browse",
        scrollable: bool = True,
    ) -> tuple[ttk.Frame, ttk.Treeview]:
        """Создаёт таблицу Treeview с вертикальной прокруткой и чередованием строк."""

        frame = ttk.Frame(parent, style="Card.TFrame")
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        tree = ttk.Treeview(
            frame,
            columns=[column[0] for column in columns],
            show="headings",
            height=height,
            selectmode=selectmode,
        )
        for key, heading, width, anchor, stretch in columns:
            tree.heading(key, text=heading, anchor=anchor)
            tree.column(
                key,
                width=self.px(width),
                minwidth=self.px(44),
                anchor=anchor,
                stretch=stretch,
            )

        tree.grid(row=0, column=0, sticky="nsew")
        if scrollable:
            scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            scrollbar.grid(row=0, column=1, sticky="ns")

        tree.tag_configure("odd", background=ROW_ALT)
        tree.tag_configure("even", background=CARD)
        return frame, tree

    @staticmethod
    def _clear_tree(tree: ttk.Treeview) -> None:
        children = tree.get_children()
        if children:
            tree.delete(*children)
