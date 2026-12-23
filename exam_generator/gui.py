"""Главное окно приложения: генерация, сводка, экспорт, сборка вкладок."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib

matplotlib.use("TkAgg")

from .analytics import difficulty_statistics, uniqueness_report
from .data_loader import QuestionBank
from .exporters import export_variants_docx, export_variants_pdf
from .genetic import GAConfig, GAResult, evaluate_fitness, generate_variants
from .ui_base import (
    BG,
    BORDER,
    CARD,
    HEADER,
    MUTED,
    PRIMARY,
    SUCCESS,
    TEXT,
    WARNING,
    UiBase,
    enable_dpi_awareness,
)
from .ui_editor import EditorTabMixin
from .ui_insights import InsightsTabMixin


class ExamApp(EditorTabMixin, InsightsTabMixin, UiBase, tk.Tk):
    """Главное окно генератора вариантов экзаменационных вопросов."""

    def __init__(self, bank: QuestionBank) -> None:
        enable_dpi_awareness()
        super().__init__()
        self.withdraw()

        self.bank = bank
        self.variants: list[list[int]] = []
        self.active_config: GAConfig | None = None
        self.last_result: GAResult | None = None
        self.manual_edit = False

        # Масштаб интерфейса берётся из DPI экрана (100 % = 1.0).
        self.scale = min(2.0, max(1.0, self.winfo_fpixels("1i") / 96.0))
        self.font_family = self._pick_font_family()
        self.chart_dpi = 100.0 * self.scale

        self.status_var = tk.StringVar(value="Загрузка базы вопросов…")
        self.footer_summary_var = tk.StringVar(value="")
        self.gen_caption_var = tk.StringVar(value="")

        self.title("Генератор вариантов экзаменационных вопросов")
        self.configure(bg=BG)
        self.option_add("*TCombobox*Listbox.font", (self.font_family, 10))

        self._configure_style()
        self._set_window_geometry()
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_notebook()
        self._build_statusbar()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<F5>", lambda _event: self._generate())

        # Сразу показываем заполненное окно: параметры по умолчанию допустимы.
        self._generate(silent=True)
        self.deiconify()

    # ------------------------------------------------------------------ #
    #                          Оформление окна                            #
    # ------------------------------------------------------------------ #

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        base_font = (self.font_family, 10)
        bold_font = (self.font_family, 10, "bold")
        style.configure(".", font=base_font, background=BG, foreground=TEXT)
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Card.TLabel", background=CARD, foreground=TEXT)
        style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED)

        style.configure(
            "TLabelframe",
            background=CARD,
            bordercolor=BORDER,
            relief="solid",
            borderwidth=1,
        )
        style.configure(
            "TLabelframe.Label",
            background=CARD,
            foreground=HEADER,
            font=bold_font,
        )

        style.configure(
            "TNotebook",
            background=BG,
            borderwidth=0,
            tabmargins=(self.px(8), self.px(4), self.px(8), 0),
        )
        style.configure(
            "TNotebook.Tab",
            background="#DEE7F0",
            foreground="#40566D",
            padding=(self.px(18), self.px(9)),
            font=bold_font,
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", CARD), ("active", "#EBF1F7")],
            foreground=[("selected", "#174B64")],
            expand=[("selected", (0, 0, 0, 0))],
        )

        style.configure(
            "Treeview",
            background=CARD,
            fieldbackground=CARD,
            foreground=TEXT,
            rowheight=self.px(30),
            bordercolor=BORDER,
            borderwidth=1,
            font=base_font,
        )
        style.map(
            "Treeview",
            background=[("selected", "#D5E7F5")],
            foreground=[("selected", TEXT)],
        )
        style.configure(
            "Treeview.Heading",
            background="#E8EEF5",
            foreground="#1F3A52",
            font=bold_font,
            relief="flat",
            padding=(self.px(8), self.px(6)),
            borderwidth=0,
        )
        style.map("Treeview.Heading", background=[("active", "#DCE7F1")])

        border_options = {
            "bordercolor": BORDER,
            "lightcolor": BORDER,
            "darkcolor": BORDER,
        }
        focus_border = {
            "bordercolor": [("focus", PRIMARY)],
            "lightcolor": [("focus", PRIMARY)],
            "darkcolor": [("focus", PRIMARY)],
        }
        style.configure(
            "TCombobox",
            fieldbackground=CARD,
            background="#E4ECF4",
            foreground=TEXT,
            arrowcolor=PRIMARY,
            padding=(self.px(6), self.px(5)),
            **border_options,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", CARD)],
            foreground=[("readonly", TEXT)],
            selectbackground=[("readonly", CARD)],
            selectforeground=[("readonly", TEXT)],
            background=[("active", "#D8E4EF")],
            **focus_border,
        )
        style.configure(
            "TEntry",
            fieldbackground=CARD,
            foreground=TEXT,
            padding=(self.px(6), self.px(5)),
            **border_options,
        )
        style.map("TEntry", **focus_border)
        style.configure(
            "TSpinbox",
            fieldbackground=CARD,
            foreground=TEXT,
            background="#E4ECF4",
            arrowcolor=PRIMARY,
            padding=(self.px(6), self.px(5)),
            **border_options,
        )
        style.map("TSpinbox", **focus_border)

    def _set_window_geometry(self) -> None:
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        width = min(self.px(1320), screen_width - self.px(60))
        height = min(self.px(870), screen_height - self.px(90))
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2 - self.px(8))
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(
            min(self.px(1080), screen_width - self.px(30)),
            min(self.px(700), screen_height - self.px(80)),
        )

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=HEADER, height=self.px(88))
        header.grid(row=0, column=0, sticky="ew")
        header.grid_propagate(False)
        header.grid_columnconfigure(0, weight=1)

        title_block = tk.Frame(header, bg=HEADER)
        title_block.grid(row=0, column=0, sticky="w", padx=self.px(24), pady=self.px(13))
        tk.Label(
            title_block,
            text="Генератор вариантов экзаменационных вопросов",
            bg=HEADER,
            fg="#FFFFFF",
            font=(self.font_family, 19, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_block,
            text="Генетический алгоритм · равная сложность · равное покрытие тем · минимальное пересечение",
            bg=HEADER,
            fg="#B9D1E8",
            font=(self.font_family, 10),
        ).pack(anchor="w", pady=(self.px(4), 0))

        actions = tk.Frame(header, bg=HEADER)
        actions.grid(row=0, column=1, sticky="e", padx=self.px(24))
        self.export_docx_button = self._tk_button(
            actions, "Экспорт в Word", self._export_word, kind="header"
        )
        self.export_docx_button.pack(side="left", padx=(0, self.px(8)))
        self.export_pdf_button = self._tk_button(
            actions, "Экспорт в PDF", self._export_pdf, kind="header"
        )
        self.export_pdf_button.pack(side="left")

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=self.px(16),
            pady=(self.px(12), self.px(8)),
        )

        self.generation_tab = self._build_generation_tab()
        self.editor_tab = self._build_editor_tab()
        self.difficulty_tab = self._build_difficulty_tab()
        self.uniqueness_tab = self._build_uniqueness_tab()
        self.bank_tab = self._build_bank_tab()

        self.notebook.add(self.generation_tab, text="Генерация")
        self.notebook.add(self.editor_tab, text="Редактор вариантов")
        self.notebook.add(self.difficulty_tab, text="Распределение сложности")
        self.notebook.add(self.uniqueness_tab, text="Пересечения и уникальность")
        self.notebook.add(self.bank_tab, text="База вопросов")

    def _build_statusbar(self) -> None:
        bar = tk.Frame(self, bg="#E8EEF5", height=self.px(34))
        bar.grid(row=2, column=0, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(0, weight=1)
        tk.Label(
            bar,
            textvariable=self.status_var,
            bg="#E8EEF5",
            fg="#334155",
            font=(self.font_family, 9),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=self.px(18))
        tk.Label(
            bar,
            textvariable=self.footer_summary_var,
            bg="#E8EEF5",
            fg=MUTED,
            font=(self.font_family, 9),
            anchor="e",
        ).grid(row=0, column=1, sticky="e", padx=self.px(18))

    # ------------------------------------------------------------------ #
    #                    Вкладка «Генерация» (интерфейс)                  #
    # ------------------------------------------------------------------ #

    def _build_generation_tab(self) -> ttk.Frame:
        self.var_count_var = tk.StringVar(value="3")
        self.target_var = tk.StringVar(value="3.0")
        self.population_var = tk.StringVar(value="100")
        self.generations_var = tk.StringVar(value="400")
        self.crossover_var = tk.StringVar(value="0.85")
        self.mutation_var = tk.StringVar(value="0.03")
        self.penalty_var = tk.StringVar(value="1.0")
        self.seed_var = tk.StringVar(value="")

        tab = ttk.Frame(self.notebook, padding=(0, self.px(10), 0, 0))
        tab.grid_columnconfigure(0, minsize=self.px(342), weight=0)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = ttk.LabelFrame(tab, text=" Параметры генерации ", padding=self.px(14))
        left.grid(row=0, column=0, sticky="nsew", padx=(0, self.px(12)))
        left.grid_columnconfigure(1, weight=1)
        row = 0

        def add_row(label_text: str, widget: tk.Misc) -> None:
            nonlocal row
            ttk.Label(left, text=label_text, style="Card.TLabel").grid(
                row=row, column=0, sticky="w", padx=(0, self.px(10)), pady=(0, self.px(8))
            )
            widget.grid(row=row, column=1, sticky="ew", pady=(0, self.px(8)))
            row += 1

        control_font = (self.font_family, 10)
        add_row(
            "Число вариантов",
            ttk.Combobox(
                left,
                textvariable=self.var_count_var,
                values=("3", "4", "5"),
                state="readonly",
                width=8,
                font=control_font,
            ),
        )
        per_topic = 10 // len(self.bank.topics)
        questions_text = (
            f"10  (по {per_topic} на тему)"
            if 10 % len(self.bank.topics) == 0
            else "10"
        )
        add_row("Вопросов в варианте", ttk.Label(left, text=questions_text, style="Card.TLabel"))
        add_row(
            "Целевая сложность",
            ttk.Spinbox(
                left, from_=1.0, to=5.0, increment=0.1,
                textvariable=self.target_var, width=9, font=control_font,
            ),
        )
        add_row(
            "Размер популяции",
            ttk.Spinbox(
                left, from_=20, to=400, increment=10,
                textvariable=self.population_var, width=9, font=control_font,
            ),
        )
        add_row(
            "Число поколений",
            ttk.Spinbox(
                left, from_=50, to=3000, increment=50,
                textvariable=self.generations_var, width=9, font=control_font,
            ),
        )
        add_row(
            "Вероятность кроссовера",
            ttk.Spinbox(
                left, from_=0.0, to=1.0, increment=0.05,
                textvariable=self.crossover_var, width=9, font=control_font,
            ),
        )
        add_row(
            "Вероятность мутации",
            ttk.Spinbox(
                left, from_=0.0, to=1.0, increment=0.01,
                textvariable=self.mutation_var, width=9, font=control_font,
            ),
        )
        add_row(
            "Штраф λ за пересечения",
            ttk.Spinbox(
                left, from_=0.0, to=10.0, increment=0.1,
                textvariable=self.penalty_var, width=9, font=control_font,
            ),
        )

        seed_frame = ttk.Frame(left, style="Card.TFrame")
        seed_frame.grid_columnconfigure(0, weight=1)
        ttk.Entry(seed_frame, textvariable=self.seed_var, width=10, font=control_font).grid(
            row=0, column=0, sticky="ew"
        )
        ttk.Label(
            seed_frame, text="пусто — случайно", style="CardMuted.TLabel"
        ).grid(row=0, column=1, sticky="w", padx=(self.px(8), 0))
        add_row("Seed (необязательно)", seed_frame)

        ttk.Separator(left, orient="horizontal").grid(
            row=row, column=0, columnspan=2, sticky="ew", pady=(self.px(2), self.px(12))
        )
        row += 1
        self.generate_button = self._tk_button(
            left,
            "Сгенерировать варианты",
            self._generate,
            padx=self.px(14),
            pady=self.px(10),
        )
        self.generate_button.grid(row=row, column=0, columnspan=2, sticky="ew")
        row += 1

        note = (
            "Хромосома: V × 10 ID (по 2 вопроса на тему).\n"
            "Многоточечный кроссовер, мутация заменой, турнирный отбор, элитизм.\n"
            "Fitness = Σ (средняя − цель)² + λ · пересечения."
        )
        tk.Label(
            left,
            text=note,
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
            justify="left",
            anchor="w",
            wraplength=self.px(294),
        ).grid(
            row=row, column=0, columnspan=2, sticky="ew", pady=(self.px(12), 0)
        )

        right = ttk.Frame(tab)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        cards = tk.Frame(right, bg=BG)
        cards.grid(row=0, column=0, sticky="ew")
        for column in range(4):
            cards.grid_columnconfigure(column, weight=1, uniform="cards")
        self.card_fitness_value, self.card_fitness_sub = self._stat_card(
            cards, 0, "Fitness", PRIMARY
        )
        self.card_variants_value, self.card_variants_sub = self._stat_card(
            cards, 1, "Варианты", HEADER
        )
        self.card_overlap_value, self.card_overlap_sub = self._stat_card(
            cards, 2, "Пересечения", SUCCESS
        )
        self.card_time_value, self.card_time_sub = self._stat_card(
            cards, 3, "Время расчёта", HEADER
        )

        table_card = ttk.LabelFrame(
            right, text=" Состав и баланс вариантов ", padding=self.px(12)
        )
        table_card.grid(row=1, column=0, sticky="nsew", pady=(self.px(12), 0))
        table_card.grid_columnconfigure(0, weight=1)
        table_card.grid_rowconfigure(1, weight=1)
        tk.Label(
            table_card,
            textvariable=self.gen_caption_var,
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
            anchor="w",
            justify="left",
        ).grid(row=0, column=0, sticky="ew", pady=(0, self.px(8)))

        columns = [
            ("variant", "Вариант", 86, "center", False),
            ("average", "Средняя сложность", 148, "center", False),
            ("deviation", "|Δ| от цели", 100, "center", False),
            ("range", "Мин–макс", 96, "center", False),
            ("uniqueness", "Уникальность", 118, "center", False),
            ("ids", "Состав варианта (ID вопросов)", 330, "w", True),
        ]
        tree_frame, self.gen_tree = self._make_treeview(
            table_card, columns, height=5, scrollable=False
        )
        tree_frame.grid(row=1, column=0, sticky="nsew")
        return tab

    def _stat_card(
        self, parent: tk.Misc, column: int, title: str, value_color: str
    ) -> tuple[tk.Label, tk.Label]:
        card = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.grid(
            row=0,
            column=column,
            sticky="nsew",
            padx=(0 if column == 0 else self.px(10), 0),
        )
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=self.px(14), pady=self.px(11))
        tk.Label(
            inner,
            text=title.upper(),
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 8, "bold"),
            anchor="w",
        ).pack(fill="x")
        value = tk.Label(
            inner,
            text="—",
            bg=CARD,
            fg=value_color,
            font=(self.font_family, 20, "bold"),
            anchor="w",
        )
        value.pack(fill="x", pady=(self.px(3), 0))
        sub = tk.Label(
            inner,
            text="",
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
            anchor="w",
        )
        sub.pack(fill="x")
        return value, sub

    # ------------------------------------------------------------------ #
    #                  Генерация и обновление данных                      #
    # ------------------------------------------------------------------ #

    def _read_config(self) -> GAConfig:
        def as_float(variable: tk.StringVar, name: str) -> float:
            raw = variable.get().strip().replace(",", ".")
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError(f"Поле «{name}»: введите число.") from exc
            if not math.isfinite(value):
                raise ValueError(f"Поле «{name}»: введите конечное число.")
            return value

        def as_int(variable: tk.StringVar, name: str) -> int:
            raw = variable.get().strip()
            try:
                return int(raw)
            except ValueError as exc:
                raise ValueError(f"Поле «{name}»: введите целое число.") from exc

        seed_text = self.seed_var.get().strip()
        seed: int | None
        if seed_text:
            try:
                seed = int(seed_text)
            except ValueError as exc:
                raise ValueError(
                    "Поле «Seed»: введите целое число или оставьте поле пустым."
                ) from exc
        else:
            seed = None

        config = GAConfig(
            variant_count=int(self.var_count_var.get()),
            questions_per_variant=10,
            target_difficulty=as_float(self.target_var, "Целевая сложность"),
            population_size=as_int(self.population_var, "Размер популяции"),
            generations=as_int(self.generations_var, "Число поколений"),
            crossover_rate=as_float(self.crossover_var, "Вероятность кроссовера"),
            mutation_rate=as_float(self.mutation_var, "Вероятность мутации"),
            overlap_penalty=as_float(self.penalty_var, "Штраф λ за пересечения"),
            seed=seed,
        )
        config.validate(self.bank)
        return config

    def _generate(self, silent: bool = False) -> None:
        try:
            config = self._read_config()
        except ValueError as exc:
            messagebox.showwarning("Проверьте параметры", str(exc), parent=self)
            return

        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            result = generate_variants(self.bank, config)
        except ValueError as exc:
            messagebox.showwarning("Проверьте параметры", str(exc), parent=self)
            return
        except Exception as exc:
            messagebox.showerror(
                "Ошибка генерации", f"Не удалось выполнить генерацию:\n{exc}", parent=self
            )
            return
        finally:
            self.configure(cursor="")

        self.variants = [list(variant) for variant in result.variants]
        self.active_config = config
        self.last_result = result
        self.manual_edit = False
        self.editor_variant_var.set("1")
        self._refresh_all_views(editor_select=(0, 0))
        self.status_var.set(
            f"Готово: сформировано {len(self.variants)} вариантов по "
            f"{len(self.variants[0])} вопросов за {result.elapsed_seconds:.2f} с "
            f"(поколений: {result.generations_run})."
        )

    def _refresh_all_views(self, editor_select: tuple[int, int] = (0, 0)) -> None:
        if not self.variants or self.active_config is None or self.last_result is None:
            return
        self._refresh_generation_summary()
        self._refresh_editor(select_index=editor_select[1])
        self._refresh_difficulty()
        self._refresh_uniqueness()
        self._refresh_footer()

    def _refresh_generation_summary(self) -> None:
        if not self.variants or self.active_config is None or self.last_result is None:
            return
        config = self.active_config
        result = self.last_result
        breakdown = evaluate_fitness(
            self.variants, self.bank, config.target_difficulty, config.overlap_penalty
        )
        report = uniqueness_report(self.variants)
        stats = difficulty_statistics(self.variants, self.bank, config.target_difficulty)

        self.card_fitness_value.configure(
            text=f"{breakdown.total:.4f}",
            fg=SUCCESS if breakdown.total <= 1e-9 else PRIMARY,
        )
        self.card_fitness_sub.configure(
            text=f"поколений: {result.generations_run} / {config.generations}"
        )
        self.card_variants_value.configure(text=f"{len(self.variants)} × {len(self.variants[0])}")
        self.card_variants_sub.configure(
            text=f"всего позиций: {sum(len(variant) for variant in self.variants)}"
        )
        self.card_overlap_value.configure(
            text=str(breakdown.total_overlap),
            fg=SUCCESS if breakdown.total_overlap == 0 else WARNING,
        )
        self.card_overlap_sub.configure(text="совпадений в парах вариантов")
        self.card_time_value.configure(text=f"{result.elapsed_seconds:.2f} с")
        self.card_time_sub.configure(text="последняя генерация")

        seed_text = "случайный" if config.seed is None else str(config.seed)
        caption = (
            f"Seed: {seed_text}  ·  Поколений: {result.generations_run} из {config.generations}"
            f"  ·  Цель: {config.target_difficulty:.2f}  ·  λ = {config.overlap_penalty:g}"
        )
        if self.manual_edit:
            caption += "  ·  есть ручные правки"
        self.gen_caption_var.set(caption)

        self._clear_tree(self.gen_tree)
        for index, (item, row) in enumerate(zip(stats, report.rows)):
            ids = ", ".join(str(question_id) for question_id in self.variants[item.number - 1])
            self.gen_tree.insert(
                "",
                "end",
                iid=str(item.number),
                values=(
                    f"Вариант {item.number}",
                    f"{item.average:.3f}",
                    f"{abs(item.deviation):.3f}",
                    f"{item.minimum}–{item.maximum}",
                    f"{row.uniqueness_percent:.1f} %",
                    ids,
                ),
                tags=("odd" if index % 2 else "even",),
            )

    def _refresh_footer(self) -> None:
        total_questions = sum(len(variant) for variant in self.variants)
        self.footer_summary_var.set(
            f"Вариантов: {len(self.variants)} · Вопросов: {total_questions}"
            f" · База: {len(self.bank)} вопр. / {len(self.bank.topics)} тем"
        )

    # ------------------------------------------------------------------ #
    #                              Экспорт                               #
    # ------------------------------------------------------------------ #

    def _export_word(self) -> None:
        self._export("docx")

    def _export_pdf(self) -> None:
        self._export("pdf")

    def _export(self, kind: str) -> None:
        if not self.variants or self.active_config is None:
            messagebox.showwarning("Экспорт", "Сначала сгенерируйте варианты.", parent=self)
            return

        if kind == "docx":
            dialog_title = "Сохранить документ Word"
            extension = ".docx"
            initial_file = "exam_variants.docx"
            filetypes = [("Документ Word", "*.docx")]
        else:
            dialog_title = "Сохранить документ PDF"
            extension = ".pdf"
            initial_file = "exam_variants.pdf"
            filetypes = [("Документ PDF", "*.pdf")]

        path = filedialog.asksaveasfilename(
            parent=self,
            title=dialog_title,
            defaultextension=extension,
            initialfile=initial_file,
            filetypes=filetypes,
        )
        if not path:
            self.status_var.set("Экспорт отменён.")
            return

        config = self.active_config
        subtitle = (
            f"Вариантов: {len(self.variants)} · Вопросов в каждом варианте: "
            f"{len(self.variants[0])} · Целевая сложность: {config.target_difficulty:.2f}"
        )
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            if kind == "docx":
                saved = export_variants_docx(
                    self.variants, self.bank, path, subtitle=subtitle
                )
            else:
                saved = export_variants_pdf(
                    self.variants, self.bank, path, subtitle=subtitle
                )
        except Exception as exc:
            messagebox.showerror(
                "Ошибка экспорта", f"Не удалось сохранить файл:\n{exc}", parent=self
            )
            self.status_var.set("Ошибка экспорта файла.")
            return
        finally:
            self.configure(cursor="")

        self.status_var.set(f"Файл сохранён: {saved}")
        messagebox.showinfo("Экспорт завершён", f"Файл сохранён:\n{saved}", parent=self)

    def _on_close(self) -> None:
        self.destroy()

