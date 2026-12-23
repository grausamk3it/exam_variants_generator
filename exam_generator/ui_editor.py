"""Вкладка «Редактор вариантов»: ручная замена вопроса той же темы."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from .analytics import difficulty_statistics, overlap_matrix
from .ui_base import BORDER, CARD, MUTED, PRIMARY, TEXT


class EditorTabMixin:
    """Методы вкладки ручной корректировки вариантов."""

    def _build_editor_tab(self) -> None:
        self.editor_rows: list[int] = []
        self.candidate_ids: list[int] = []
        self.editor_selected_index: int | None = None

        tab = ttk.Frame(self.notebook, padding=(0, self.px(10), 0, 0))
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        top = tk.Frame(tab, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        top.grid(row=0, column=0, sticky="ew")
        top_inner = tk.Frame(top, bg=CARD)
        top_inner.pack(fill="x", padx=self.px(14), pady=self.px(10))

        tk.Label(
            top_inner,
            text="Вариант:",
            bg=CARD,
            fg=TEXT,
            font=(self.font_family, 10, "bold"),
        ).pack(side="left")
        self.editor_variant_var = tk.StringVar(value="1")
        self.editor_variant_combo = ttk.Combobox(
            top_inner,
            textvariable=self.editor_variant_var,
            state="readonly",
            width=5,
            font=(self.font_family, 10),
        )
        self.editor_variant_combo.pack(side="left", padx=(self.px(8), 0))
        self.editor_variant_combo.bind("<<ComboboxSelected>>", self._on_editor_variant_changed)

        self.editor_variant_info_var = tk.StringVar(value="")
        tk.Label(
            top_inner,
            textvariable=self.editor_variant_info_var,
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 10),
        ).pack(side="left", padx=(self.px(18), 0))
        tk.Label(
            top_inner,
            text="Замена сохраняет тему и покрытие",
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
        ).pack(side="right")

        below = ttk.Frame(tab)
        below.grid(row=1, column=0, sticky="nsew", pady=(self.px(10), 0))
        below.grid_rowconfigure(0, weight=1)
        below.grid_columnconfigure(0, weight=5, uniform="editor")
        below.grid_columnconfigure(1, weight=4, uniform="editor")

        left_card = ttk.LabelFrame(below, text=" Вопросы варианта ", padding=self.px(10))
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, self.px(10)))
        left_card.grid_rowconfigure(0, weight=1)
        left_card.grid_columnconfigure(0, weight=1)
        editor_columns = [
            ("number", "№", 36, "center", False),
            ("id", "ID", 46, "center", False),
            ("topic", "Тема", 205, "w", False),
            ("difficulty", "Сложность", 96, "center", False),
            ("text", "Текст вопроса", 200, "w", True),
        ]
        tree_frame, self.editor_tree = self._make_treeview(
            left_card, editor_columns, height=10, scrollable=False
        )
        tree_frame.grid(row=0, column=0, sticky="nsew")
        self.editor_tree.bind("<<TreeviewSelect>>", self._on_editor_select)

        right = ttk.Frame(below)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        info_card = ttk.LabelFrame(right, text=" Выбранный вопрос ", padding=self.px(10))
        info_card.grid(row=0, column=0, sticky="ew")
        info_card.grid_columnconfigure(0, weight=1)

        self.selected_meta_var = tk.StringVar(value="Вопрос не выбран")
        tk.Label(
            info_card,
            textvariable=self.selected_meta_var,
            bg=CARD,
            fg=PRIMARY,
            font=(self.font_family, 10, "bold"),
            anchor="w",
            justify="left",
            wraplength=self.px(430),
        ).grid(row=0, column=0, sticky="ew")
        self.selected_text = tk.Text(
            info_card,
            height=3,
            wrap="word",
            relief="flat",
            borderwidth=0,
            bg=CARD,
            fg=TEXT,
            font=(self.font_family, 11),
            padx=0,
            pady=self.px(6),
            highlightthickness=0,
            cursor="arrow",
        )
        self.selected_text.grid(row=1, column=0, sticky="ew")
        self.selected_text.configure(state="disabled")

        replace_card = ttk.LabelFrame(right, text=" Замена вопроса ", padding=self.px(10))
        replace_card.grid(row=1, column=0, sticky="nsew", pady=(self.px(10), 0))
        replace_card.grid_columnconfigure(0, weight=1)
        replace_card.grid_rowconfigure(1, weight=1)

        self.replace_hint_var = tk.StringVar(value="Выберите вопрос в варианте слева")
        ttk.Label(
            replace_card,
            textvariable=self.replace_hint_var,
            style="CardMuted.TLabel",
            wraplength=self.px(460),
            justify="left",
        ).grid(row=0, column=0, sticky="w", pady=(0, self.px(8)))

        replace_columns = [
            ("id", "ID", 50, "center", False),
            ("difficulty", "Сложность", 96, "center", False),
            ("text", "Допустимые вопросы той же темы", 250, "w", True),
        ]
        replace_frame, self.replace_tree = self._make_treeview(
            replace_card, replace_columns, height=7
        )
        replace_frame.grid(row=1, column=0, sticky="nsew")
        self.replace_tree.bind("<<TreeviewSelect>>", self._on_candidate_select)
        self.replace_tree.bind("<Double-1>", self._on_candidate_double_click)

        self.replace_button = self._tk_button(
            replace_card,
            "Заменить выбранный вопрос",
            self._replace_selected,
            state="disabled",
            padx=self.px(14),
            pady=self.px(9),
        )
        self.replace_button.grid(row=2, column=0, sticky="ew", pady=(self.px(10), 0))
        return tab

    # ------------------------------------------------------------------ #
    #                        Отображение и события                       #
    # ------------------------------------------------------------------ #

    def _current_editor_variant_index(self) -> int:
        try:
            return int(self.editor_variant_var.get()) - 1
        except (TypeError, ValueError):
            return 0

    def _set_selected_text(self, text: str) -> None:
        self.selected_text.configure(state="normal")
        self.selected_text.delete("1.0", "end")
        self.selected_text.insert("1.0", text)
        chars_per_line = max(30, int(self.px(430) / max(1.0, self.px(7.0))))
        lines = max(2, min(7, math.ceil(len(text) / chars_per_line))) if text else 2
        self.selected_text.configure(height=lines, state="disabled")

    def _refresh_editor(self, select_index: int = 0) -> None:
        if not self.variants or self.active_config is None:
            self._clear_tree(self.editor_tree)
            self._clear_tree(self.replace_tree)
            self.editor_rows = []
            self.candidate_ids = []
            self.editor_selected_index = None
            self.selected_meta_var.set("Вопрос не выбран")
            self._set_selected_text("")
            self.replace_hint_var.set("Нет вариантов для редактирования")
            self.replace_button.configure(state="disabled")
            self.editor_variant_info_var.set("")
            return

        values = [str(index) for index in range(1, len(self.variants) + 1)]
        self.editor_variant_combo.configure(values=values)
        if self.editor_variant_var.get() not in values:
            self.editor_variant_var.set("1")
        self._populate_editor(select_index)

    def _populate_editor(self, select_index: int) -> None:
        v_idx = min(max(self._current_editor_variant_index(), 0), len(self.variants) - 1)
        self.editor_variant_var.set(str(v_idx + 1))
        variant = self.variants[v_idx]
        self.editor_rows = list(variant)
        self._clear_tree(self.editor_tree)
        for row_idx, question_id in enumerate(variant):
            question = self.bank.by_id[question_id]
            self.editor_tree.insert(
                "",
                "end",
                iid=str(row_idx),
                values=(
                    row_idx + 1,
                    question_id,
                    question.topic,
                    question.difficulty,
                    question.text,
                ),
                tags=("odd" if row_idx % 2 else "even",),
            )

        config = self.active_config
        stats = difficulty_statistics(self.variants, self.bank, config.target_difficulty)[v_idx]
        matrix = overlap_matrix(self.variants)
        overlap_with_others = sum(
            matrix[v_idx][j] for j in range(len(self.variants)) if j != v_idx
        )
        self.editor_variant_info_var.set(
            f"Средняя сложность: {stats.average:.2f}  ·  цель: {config.target_difficulty:.2f}"
            f"  ·  пересечений с другими вариантами: {overlap_with_others}"
        )

        self.editor_selected_index = max(0, min(select_index, len(variant) - 1))
        item = str(self.editor_selected_index)
        self.editor_tree.selection_set(item)
        self.editor_tree.focus(item)
        self.editor_tree.see(item)
        self._update_question_details(v_idx, self.editor_selected_index)

    def _on_editor_variant_changed(self, _event: tk.Event | None = None) -> None:
        self._populate_editor(0)

    def _on_editor_select(self, _event: tk.Event | None = None) -> None:
        selection = self.editor_tree.selection()
        if not selection or not self.variants:
            return
        try:
            index = int(selection[0])
        except ValueError:
            return
        v_idx = min(max(self._current_editor_variant_index(), 0), len(self.variants) - 1)
        self.editor_selected_index = index
        self._update_question_details(v_idx, index)

    def _update_question_details(self, v_idx: int, index: int | None) -> None:
        self._clear_tree(self.replace_tree)
        self.candidate_ids = []
        self.replace_button.configure(state="disabled")

        if (
            index is None
            or v_idx >= len(self.variants)
            or not (0 <= index < len(self.variants[v_idx]))
        ):
            self.selected_meta_var.set("Вопрос не выбран")
            self._set_selected_text("")
            self.replace_hint_var.set("Выберите вопрос в варианте слева")
            return

        variant = self.variants[v_idx]
        question = self.bank.by_id[variant[index]]
        self.selected_meta_var.set(
            f"ID {question.id}  ·  {question.topic}  ·  сложность {question.difficulty} из 5"
        )
        self._set_selected_text(question.text)

        current_ids = set(variant)
        candidates = sorted(
            (
                item
                for item in self.bank.by_topic[question.topic]
                if item.id not in current_ids
            ),
            key=lambda item: (item.difficulty, item.id),
        )
        self.candidate_ids = [item.id for item in candidates]
        for row_idx, item in enumerate(candidates):
            self.replace_tree.insert(
                "",
                "end",
                iid=str(row_idx),
                values=(item.id, item.difficulty, item.text),
                tags=("odd" if row_idx % 2 else "even",),
            )

        if candidates:
            self.replace_hint_var.set(
                f"Тема «{question.topic}»: доступно вопросов для замены — {len(candidates)}"
            )
        else:
            self.replace_hint_var.set(f"По теме «{question.topic}» нет других доступных вопросов")

    def _on_candidate_select(self, _event: tk.Event | None = None) -> None:
        has_selection = bool(self.replace_tree.selection()) and self.editor_selected_index is not None
        self.replace_button.configure(state="normal" if has_selection else "disabled")

    def _on_candidate_double_click(self, event: tk.Event) -> str:
        row = self.replace_tree.identify_row(event.y)
        if not row:
            return "break"
        self.replace_tree.selection_set(row)
        self.replace_tree.focus(row)
        self.replace_button.configure(state="normal")
        self._replace_selected()
        return "break"

    def _replace_selected(self) -> None:
        if not self.variants or self.active_config is None:
            return
        selection = self.replace_tree.selection()
        if not selection or self.editor_selected_index is None:
            return
        v_idx = min(max(self._current_editor_variant_index(), 0), len(self.variants) - 1)
        index = self.editor_selected_index
        if not (0 <= index < len(self.variants[v_idx])):
            return
        try:
            candidate_index = int(selection[0])
        except ValueError:
            return
        if not (0 <= candidate_index < len(self.candidate_ids)):
            return

        new_id = self.candidate_ids[candidate_index]
        old_id = self.variants[v_idx][index]
        if new_id == old_id:
            return
        old_question = self.bank.by_id[old_id]
        new_question = self.bank.by_id[new_id]
        if old_question.topic != new_question.topic:
            return

        self.variants[v_idx][index] = new_id
        self.manual_edit = True
        self._refresh_all_views(editor_select=(v_idx, index))
        self.status_var.set(
            f"Ручная корректировка: вариант {v_idx + 1}, вопрос ID {old_id} заменён "
            f"на ID {new_id} (тема «{new_question.topic}»)."
        )
