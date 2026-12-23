"""Вкладки «Сложность», «Пересечения и уникальность» и «База вопросов»."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .analytics import (
    VariantDifficulty,
    difficulty_statistics,
    overlap_matrix,
    uniqueness_report,
)
from .models import DIFFICULTY_LEVELS
from .ui_base import (
    BORDER,
    CARD,
    DIFFICULTY_COLORS,
    MUTED,
    SOFT,
    SUCCESS,
    TEXT,
    WARNING,
    format_signed,
)

ALL_TOPICS = "Все темы"
ALL_DIFFICULTIES = "Все"


class InsightsTabMixin:
    """Визуализация сложности, матрица пересечений, уникальность и база вопросов."""

    # ------------------------------------------------------------------ #
    #                 Вкладка «Распределение сложности»                   #
    # ------------------------------------------------------------------ #

    def _build_difficulty_tab(self) -> None:
        self._diff_stats: list[VariantDifficulty] = []

        tab = ttk.Frame(self.notebook, padding=(0, self.px(10), 0, 0))
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=3)
        tab.grid_rowconfigure(1, weight=2)

        chart_card = tk.Frame(tab, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        chart_card.grid(row=0, column=0, sticky="nsew")
        chart_card.grid_rowconfigure(0, weight=1)
        chart_card.grid_columnconfigure(0, weight=1)

        # Небольшая стартовая высота рисунка: запрашиваемый размер холста
        # не должен «съедать» таблицу под диаграммой. Реальный размер холст
        # получает от grid, а matplotlib подгоняет рисунок под него.
        self.diff_fig = Figure(figsize=(10, 2.6), dpi=self.chart_dpi, facecolor=CARD)
        self.diff_canvas = FigureCanvasTkAgg(self.diff_fig, master=chart_card)
        canvas_widget = self.diff_canvas.get_tk_widget()
        canvas_widget.configure(bg=CARD, highlightthickness=0)
        canvas_widget.grid(
            row=0, column=0, sticky="nsew", padx=self.px(8), pady=self.px(8)
        )

        self.diff_table = ttk.LabelFrame(
            tab, text=" Сложность по вариантам ", padding=self.px(10)
        )
        self.diff_table.grid(row=1, column=0, sticky="nsew", pady=(self.px(10), 0))
        self.diff_table.grid_rowconfigure(0, weight=1)
        self.diff_table.grid_columnconfigure(0, weight=1)

        columns = [
            ("variant", "Вариант", 92, "center", False),
            ("average", "Средняя сложность", 150, "center", False),
            ("deviation", "Отклонение от цели", 150, "center", False),
            ("minimum", "Мин.", 62, "center", False),
            ("maximum", "Макс.", 62, "center", False),
            *[
                (f"level_{level}", f"Сл. {level}", 64, "center", True)
                for level in DIFFICULTY_LEVELS
            ],
        ]
        tree_frame, self.diff_tree = self._make_treeview(
            self.diff_table, columns, height=5, scrollable=True
        )
        tree_frame.grid(row=0, column=0, sticky="nsew")
        return tab

    def _refresh_difficulty(self) -> None:
        if not self._diff_stats and not self.variants:
            self._clear_tree(self.diff_tree)
            self.diff_table.configure(text=" Сложность по вариантам ")
            self._draw_difficulty_chart()
            return
        if not self.variants or self.active_config is None:
            self._diff_stats = []
            self._clear_tree(self.diff_tree)
            self._draw_difficulty_chart()
            return

        config = self.active_config
        stats = difficulty_statistics(self.variants, self.bank, config.target_difficulty)
        self._diff_stats = stats
        self.diff_table.configure(
            text=f" Сложность по вариантам · целевая сложность {config.target_difficulty:.2f} "
        )
        self._clear_tree(self.diff_tree)
        for index, item in enumerate(stats):
            self.diff_tree.insert(
                "",
                "end",
                iid=str(item.number),
                values=(
                    f"Вариант {item.number}",
                    f"{item.average:.3f}",
                    format_signed(item.deviation),
                    item.minimum,
                    item.maximum,
                    *item.counts,
                ),
                tags=("odd" if index % 2 else "even",),
            )
        self._draw_difficulty_chart()

    def _draw_difficulty_chart(self) -> None:
        figure = self.diff_fig
        figure.clear()

        if not self._diff_stats or self.active_config is None:
            axes = figure.add_subplot(111)
            axes.axis("off")
            axes.text(
                0.5,
                0.5,
                "Нет данных для визуализации",
                ha="center",
                va="center",
                fontsize=12,
                color=MUTED,
                transform=axes.transAxes,
            )
            self.diff_canvas.draw_idle()
            return

        target = self.active_config.target_difficulty
        stats = self._diff_stats
        positions = np.arange(len(stats))
        labels = [f"Вариант {item.number}" for item in stats]
        short_labels = [f"Вар. {item.number}" for item in stats]

        ax_distribution, ax_deviation = figure.subplots(
            1, 2, gridspec_kw={"width_ratios": [1.55, 1.0]}
        )
        figure.subplots_adjust(left=0.065, right=0.985, top=0.84, bottom=0.15, wspace=0.24)

        # Левая диаграмма — накопленное распределение вопросов по уровням сложности.
        bottom = np.zeros(len(stats))
        max_total = max(sum(item.counts) for item in stats)
        for level_index, (level, color) in enumerate(zip(DIFFICULTY_LEVELS, DIFFICULTY_COLORS)):
            heights = np.array([item.counts[level_index] for item in stats], dtype=float)
            ax_distribution.bar(
                positions,
                heights,
                bottom=bottom,
                width=0.58,
                color=color,
                edgecolor=CARD,
                linewidth=0.8,
                label=f"Сложность {level}",
                zorder=2,
            )
            for x_pos, height, base in zip(positions, heights, bottom):
                if height > 0:
                    ax_distribution.text(
                        x_pos,
                        base + height / 2,
                        f"{int(height)}",
                        ha="center",
                        va="center",
                        fontsize=8.5,
                        fontweight="bold",
                        color="#FFFFFF" if level in (1, 5) else "#3A2E12",
                        zorder=3,
                    )
            bottom += heights

        ax_distribution.set_title(
            "Распределение вопросов по сложности",
            loc="left",
            fontsize=12,
            fontweight="bold",
            color=TEXT,
            pad=10,
        )
        ax_distribution.set_xticks(positions, labels)
        ax_distribution.set_ylabel("Количество вопросов в варианте", fontsize=9.5, color="#40566D")
        ax_distribution.set_ylim(0, max_total + 3.2)
        ax_distribution.set_yticks(range(0, int(max_total) + 1, 2))
        ax_distribution.legend(
            loc="upper center",
            ncol=5,
            frameon=False,
            fontsize=8.5,
            handlelength=1.0,
            columnspacing=1.1,
            borderaxespad=0.3,
        )
        self._style_axes(ax_distribution, x_rotation=0)

        # Правая диаграмма — отклонение средней сложности от целевого значения.
        deviations = [item.average - target for item in stats]
        bar_colors = [
            SUCCESS if abs(value) < 0.0005 else (WARNING if value > 0 else "#3F7FB0")
            for value in deviations
        ]
        ax_deviation.bar(positions, deviations, width=0.52, color=bar_colors, zorder=2)
        ax_deviation.axhline(0, color="#40566D", linewidth=1.0, zorder=3)
        limit = max(0.12, max(abs(value) for value in deviations) * 1.45)
        ax_deviation.set_ylim(-limit, limit)
        ax_deviation.scatter(
            positions,
            deviations,
            s=34,
            color=bar_colors,
            edgecolors=CARD,
            linewidths=0.8,
            zorder=4,
        )
        for x_pos, value in zip(positions, deviations):
            offset = limit * 0.07
            ax_deviation.text(
                x_pos,
                value + offset if value >= 0 else value - offset,
                format_signed(value),
                ha="center",
                va="bottom" if value >= 0 else "top",
                fontsize=8.5,
                fontweight="bold",
                color="#334155",
                zorder=5,
            )
        ax_deviation.set_title(
            "Отклонение средней от цели",
            loc="left",
            fontsize=12,
            fontweight="bold",
            color=TEXT,
            pad=10,
        )
        ax_deviation.set_xticks(positions, short_labels)
        ax_deviation.set_ylabel("Δ = средняя − цель", fontsize=9.5, color="#40566D")
        ax_deviation.set_xlabel(f"Целевая сложность: {target:.2f}", fontsize=9, color="#40566D", labelpad=6)
        self._style_axes(ax_deviation, x_rotation=0)

        self.diff_canvas.draw_idle()

    @staticmethod
    def _style_axes(axes, *, x_rotation: int = 0) -> None:
        axes.grid(axis="y", color="#E3EAF2", linewidth=0.8, zorder=0)
        axes.set_axisbelow(True)
        for spine_name in ("top", "right"):
            axes.spines[spine_name].set_visible(False)
        for spine_name in ("left", "bottom"):
            axes.spines[spine_name].set_color("#C9D5E2")
        axes.tick_params(colors="#40566D", labelsize=9, length=0)
        if x_rotation:
            for label in axes.get_xticklabels():
                label.set_rotation(x_rotation)

    # ------------------------------------------------------------------ #
    #              Вкладка «Пересечения и уникальность»                   #
    # ------------------------------------------------------------------ #

    def _build_uniqueness_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=(0, self.px(10), 0, 0))
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        matrix_card = ttk.LabelFrame(
            tab, text=" Матрица пересечений вопросов ", padding=self.px(12)
        )
        matrix_card.grid(row=0, column=0, sticky="ew")
        matrix_card.grid_columnconfigure(0, weight=0)
        matrix_card.grid_columnconfigure(1, weight=1)

        self.matrix_frame = tk.Frame(matrix_card, bg=CARD)
        self.matrix_frame.grid(row=0, column=0, sticky="nw")

        legend = tk.Frame(matrix_card, bg=CARD)
        legend.grid(row=0, column=1, sticky="nw", padx=(self.px(26), 0))
        tk.Label(
            legend,
            text="Число общих вопросов у пары вариантов:",
            bg=CARD,
            fg=TEXT,
            font=(self.font_family, 10, "bold"),
        ).pack(anchor="w", pady=(self.px(2), self.px(8)))
        legend_items = [
            ("0", "#1B6B45", "#E4F3EB", "нет совпадений"),
            ("1–2", "#8A5A00", "#FFF2D9", "умеренное пересечение"),
            ("3+", "#A33A2A", "#FCE7E2", "высокое пересечение"),
            ("—", "#64748B", "#EDF1F5", "диагональ (сам вариант)"),
        ]
        for sample, foreground, background, description in legend_items:
            row = tk.Frame(legend, bg=CARD)
            row.pack(anchor="w", pady=(0, self.px(5)))
            tk.Label(
                row,
                text=sample,
                width=4,
                bg=background,
                fg=foreground,
                font=(self.font_family, 9, "bold"),
                padx=self.px(6),
                pady=self.px(2),
            ).pack(side="left")
            tk.Label(
                row,
                text=description,
                bg=CARD,
                fg=MUTED,
                font=(self.font_family, 9),
            ).pack(side="left", padx=(self.px(8), 0))

        uniqueness_card = ttk.LabelFrame(
            tab, text=" Анализ уникальности вариантов ", padding=self.px(12)
        )
        uniqueness_card.grid(row=1, column=0, sticky="nsew", pady=(self.px(10), 0))
        uniqueness_card.grid_columnconfigure(0, weight=1)
        uniqueness_card.grid_rowconfigure(1, weight=1)

        self.uniq_summary_var = tk.StringVar(value="Нет данных: сгенерируйте варианты.")
        tk.Label(
            uniqueness_card,
            textvariable=self.uniq_summary_var,
            bg=CARD,
            fg=TEXT,
            font=(self.font_family, 10),
            anchor="w",
            justify="left",
            wraplength=self.px(980),
        ).grid(row=0, column=0, sticky="ew", pady=(0, self.px(10)))

        columns = [
            ("variant", "Вариант", 92, "center", False),
            ("unique", "Уникальных вопросов", 170, "center", True),
            ("percent", "Уникальность, %", 140, "center", True),
            ("max_overlap", "Макс. пересечение", 155, "center", True),
            ("jaccard", "Средний Jaccard, %", 155, "center", True),
        ]
        tree_frame, self.uniq_tree = self._make_treeview(
            uniqueness_card, columns, height=6, scrollable=False
        )
        tree_frame.grid(row=1, column=0, sticky="nsew")
        return tab

    def _refresh_uniqueness(self) -> None:
        for child in self.matrix_frame.winfo_children():
            child.destroy()
        for column in range(1, 6):
            self.matrix_frame.grid_columnconfigure(
                column, weight=0, uniform="", minsize=0
            )
        self._clear_tree(self.uniq_tree)

        if not self.variants:
            self.uniq_summary_var.set("Нет данных: сгенерируйте варианты.")
            return

        report = uniqueness_report(self.variants)
        matrix = overlap_matrix(self.variants)
        size = len(matrix)
        cell_pad_x = self.px(2)
        cell_pad_y = self.px(2)

        self.matrix_frame.grid_columnconfigure(0, weight=0, minsize=self.px(104))
        corner = tk.Label(
            self.matrix_frame,
            text="Вариант",
            bg=SOFT,
            fg="#1F3A52",
            font=(self.font_family, 10, "bold"),
            padx=self.px(10),
            pady=self.px(8),
        )
        corner.grid(row=0, column=0, sticky="nsew", padx=cell_pad_x, pady=cell_pad_y)

        for column in range(size):
            self.matrix_frame.grid_columnconfigure(column + 1, weight=1, uniform="matrix")
            header = tk.Label(
                self.matrix_frame,
                text=f"Вар. {column + 1}",
                bg=SOFT,
                fg="#1F3A52",
                font=(self.font_family, 10, "bold"),
                padx=self.px(8),
                pady=self.px(8),
            )
            header.grid(
                row=0, column=column + 1, sticky="nsew", padx=cell_pad_x, pady=cell_pad_y
            )

        for row in range(size):
            row_header = tk.Label(
                self.matrix_frame,
                text=f"Вариант {row + 1}",
                bg=SOFT,
                fg="#1F3A52",
                font=(self.font_family, 10, "bold"),
                anchor="w",
                padx=self.px(10),
                pady=self.px(8),
            )
            row_header.grid(
                row=row + 1, column=0, sticky="nsew", padx=cell_pad_x, pady=cell_pad_y
            )
            for column in range(size):
                value = matrix[row][column]
                if row == column:
                    text, background, foreground = "—", "#EDF1F5", "#7B8BA0"
                elif value == 0:
                    text, background, foreground = str(value), "#E4F3EB", "#1B6B45"
                elif value <= 2:
                    text, background, foreground = str(value), "#FFF2D9", "#8A5A00"
                else:
                    text, background, foreground = str(value), "#FCE7E2", "#A33A2A"
                cell = tk.Label(
                    self.matrix_frame,
                    text=text,
                    bg=background,
                    fg=foreground,
                    font=(self.font_family, 11 if row != column else 10, "bold"),
                    padx=self.px(10),
                    pady=self.px(7),
                )
                cell.grid(
                    row=row + 1,
                    column=column + 1,
                    sticky="nsew",
                    padx=cell_pad_x,
                    pady=cell_pad_y,
                )

        for index, item in enumerate(report.rows):
            self.uniq_tree.insert(
                "",
                "end",
                iid=str(item.number),
                values=(
                    f"Вариант {item.number}",
                    f"{item.unique_count} из {item.total}",
                    f"{item.uniqueness_percent:.1f}",
                    item.max_overlap,
                    f"{item.mean_jaccard_percent:.1f}",
                ),
                tags=("odd" if index % 2 else "even",),
            )

        self.uniq_summary_var.set(
            f"Использовано разных вопросов: {report.distinct_used} из {len(self.bank)}  ·  "
            f"Уникальность набора: {report.overall_uniqueness_percent:.1f} %  ·  "
            f"Средняя уникальность варианта: {report.average_variant_uniqueness_percent:.1f} %  ·  "
            f"Повторов в парах вариантов: {report.total_overlap}"
        )

    # ------------------------------------------------------------------ #
    #                       Вкладка «База вопросов»                       #
    # ------------------------------------------------------------------ #

    def _build_bank_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=(0, self.px(10), 0, 0))
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        filters = tk.Frame(tab, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        filters.grid(row=0, column=0, sticky="ew")
        inner = tk.Frame(filters, bg=CARD)
        inner.pack(fill="x", padx=self.px(14), pady=self.px(10))

        label_font = (self.font_family, 10, "bold")
        tk.Label(inner, text="Поиск:", bg=CARD, fg=TEXT, font=label_font).pack(side="left")
        self.bank_search_var = tk.StringVar(value="")
        search_entry = ttk.Entry(inner, textvariable=self.bank_search_var, width=26)
        search_entry.pack(side="left", padx=(self.px(8), self.px(18)))

        tk.Label(inner, text="Тема:", bg=CARD, fg=TEXT, font=label_font).pack(side="left")
        self.bank_topic_var = tk.StringVar(value=ALL_TOPICS)
        self.bank_topic_combo = ttk.Combobox(
            inner,
            textvariable=self.bank_topic_var,
            state="readonly",
            values=[ALL_TOPICS, *self.bank.topics],
            width=31,
            font=(self.font_family, 10),
        )
        self.bank_topic_combo.pack(side="left", padx=(self.px(8), self.px(18)))

        tk.Label(inner, text="Сложность:", bg=CARD, fg=TEXT, font=label_font).pack(side="left")
        self.bank_difficulty_var = tk.StringVar(value=ALL_DIFFICULTIES)
        self.bank_difficulty_combo = ttk.Combobox(
            inner,
            textvariable=self.bank_difficulty_var,
            state="readonly",
            values=[ALL_DIFFICULTIES, *[str(level) for level in DIFFICULTY_LEVELS]],
            width=6,
            font=(self.font_family, 10),
        )
        self.bank_difficulty_combo.pack(side="left", padx=(self.px(8), 0))

        self.bank_count_var = tk.StringVar(value="")
        tk.Label(
            inner,
            textvariable=self.bank_count_var,
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 10),
        ).pack(side="right")

        self.bank_topic_combo.bind("<<ComboboxSelected>>", self._on_bank_filter_changed)
        self.bank_difficulty_combo.bind("<<ComboboxSelected>>", self._on_bank_filter_changed)
        self.bank_search_var.trace_add("write", lambda *_: self._refresh_bank_table())

        card = ttk.LabelFrame(tab, text=" Вопросы базы ", padding=self.px(10))
        card.grid(row=1, column=0, sticky="nsew", pady=(self.px(10), 0))
        card.grid_rowconfigure(0, weight=1)
        card.grid_columnconfigure(0, weight=1)
        columns = [
            ("id", "ID", 52, "center", False),
            ("topic", "Тема", 250, "w", False),
            ("difficulty", "Сложность", 100, "center", False),
            ("text", "Текст вопроса", 500, "w", True),
        ]
        tree_frame, self.bank_tree = self._make_treeview(card, columns, height=16)
        tree_frame.grid(row=0, column=0, sticky="nsew")

        self._refresh_bank_table()
        return tab

    def _on_bank_filter_changed(self, _event: tk.Event | None = None) -> None:
        self._refresh_bank_table()

    def _refresh_bank_table(self) -> None:
        if not hasattr(self, "bank_tree"):
            return
        query = self.bank_search_var.get().strip().lower()
        topic_filter = self.bank_topic_var.get()
        difficulty_filter = self.bank_difficulty_var.get()

        filtered = []
        for question in self.bank.questions:
            if topic_filter != ALL_TOPICS and question.topic != topic_filter:
                continue
            if difficulty_filter != ALL_DIFFICULTIES and str(question.difficulty) != difficulty_filter:
                continue
            if query:
                haystack = f"{question.text}\n{question.topic}\n{question.id}".lower()
                if query not in haystack:
                    continue
            filtered.append(question)

        self._clear_tree(self.bank_tree)
        for index, question in enumerate(filtered):
            self.bank_tree.insert(
                "",
                "end",
                iid=str(question.id),
                values=(question.id, question.topic, question.difficulty, question.text),
                tags=("odd" if index % 2 else "even",),
            )
        self.bank_count_var.set(f"Показано: {len(filtered)} из {len(self.bank)}")
