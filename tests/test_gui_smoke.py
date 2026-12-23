"""Дымовые тесты графического интерфейса (Tkinter + matplotlib).

Тесты создают одно скрытое окно приложения и проверяют ключевые сценарии:
автогенерацию при старте, ручную замену вопроса, валидацию параметров,
фильтры базы вопросов и экспорт через диалоги сохранения.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from exam_generator.data_loader import load_question_bank  # noqa: E402
from exam_generator.topic_coverage import check_topic_coverage  # noqa: E402

DATA_FILE = PROJECT_ROOT / "data" / "questions.csv"


class GuiSmokeTests(unittest.TestCase):
    app = None  # type: ignore[assignment]

    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = load_question_bank(DATA_FILE)
        try:
            from exam_generator.gui import ExamApp

            cls.app = ExamApp(cls.bank)
        except Exception as exc:  # noqa: BLE001 - без дисплея/Tk тесты пропускаются
            raise unittest.SkipTest(f"GUI недоступен в этом окружении: {exc}")
        cls.app.withdraw()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.app is not None:
            try:
                cls.app.destroy()
            except Exception:  # noqa: BLE001
                pass
            cls.app = None

    def setUp(self) -> None:
        app = self.app
        app.var_count_var.set("3")
        app.target_var.set("3.0")
        app.population_var.set("100")
        app.generations_var.set("400")
        app.crossover_var.set("0.85")
        app.mutation_var.set("0.03")
        app.penalty_var.set("1.0")
        app.seed_var.set("5")
        app._generate()
        app.update_idletasks()

    # ------------------------------------------------------------------ #

    def test_startup_generates_balanced_variants(self) -> None:
        app = self.app
        self.assertEqual(len(app.variants), 3)
        self.assertTrue(all(len(variant) == 10 for variant in app.variants))
        self.assertFalse(app.manual_edit)
        self.assertTrue(check_topic_coverage(app.variants, self.bank, 2).passed)

        self.assertEqual(app.card_fitness_value.cget("text"), "0.0000")
        self.assertEqual(app.card_variants_value.cget("text"), "3 × 10")
        self.assertEqual(app.card_overlap_value.cget("text"), "0")
        self.assertIn("поколений:", app.card_fitness_sub.cget("text"))

        rows = [app.gen_tree.item(iid)["values"] for iid in app.gen_tree.get_children()]
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row[1], "3.000")
            self.assertEqual(row[2], "0.000")
            self.assertEqual(row[4], "100.0 %")
        self.assertEqual(len(app.gen_tree.get_children()), 3)
        self.assertEqual(len(app.uniq_tree.get_children()), 3)
        self.assertIn("Повторов в парах вариантов: 0", app.uniq_summary_var.get())
        self.assertIn("Вариантов: 3", app.footer_summary_var.get())
        titles = [app.notebook.tab(tab_id, "text") for tab_id in app.notebook.tabs()]
        self.assertEqual(
            titles,
            [
                "Генерация",
                "Редактор вариантов",
                "Распределение сложности",
                "Пересечения и уникальность",
                "База вопросов",
            ],
        )

    def test_editor_replacement_keeps_topic_and_updates_analytics(self) -> None:
        app = self.app
        app.notebook.select(app.editor_tab)
        app.editor_variant_var.set("2")
        app._populate_editor(0)
        app.update_idletasks()

        v_idx, index = 1, 0
        self.assertEqual(str(app.replace_button.cget("state")), "disabled")

        other_ids = set(app.variants[0]) | set(app.variants[2])
        candidate_index = next(
            position
            for position, question_id in enumerate(app.candidate_ids)
            if question_id in other_ids
        )
        old_id = app.variants[v_idx][index]
        expected_new_id = app.candidate_ids[candidate_index]

        app.replace_tree.selection_set(str(candidate_index))
        app._on_candidate_select()
        self.assertEqual(str(app.replace_button.cget("state")), "normal")
        app._replace_selected()
        app.update_idletasks()

        self.assertTrue(app.manual_edit)
        self.assertEqual(app.variants[v_idx][index], expected_new_id)
        self.assertEqual(
            self.bank.by_id[old_id].topic, self.bank.by_id[expected_new_id].topic
        )
        self.assertTrue(check_topic_coverage(app.variants, self.bank, 2).passed)
        self.assertNotEqual(app.card_fitness_value.cget("text"), "0.0000")
        self.assertEqual(app.card_overlap_value.cget("text"), "1")
        self.assertIn("Повторов в парах вариантов: 1", app.uniq_summary_var.get())
        caption = app.gen_caption_var.get()
        self.assertIn("есть ручные правки", caption)
        self.assertIn("Ручная корректировка", app.status_var.get())

        stats_row = app.gen_tree.item("2")["values"]
        self.assertEqual(stats_row[0], "Вариант 2")
        self.assertNotEqual(stats_row[1], "3.000")

        # Повторная генерация сбрасывает признаки ручных правок.
        app._generate()
        self.assertFalse(app.manual_edit)
        self.assertEqual(app.card_fitness_value.cget("text"), "0.0000")
        self.assertEqual(app.card_overlap_value.cget("text"), "0")
        self.assertNotIn("есть ручные правки", app.gen_caption_var.get())

    def test_editor_only_offers_same_topic_candidates(self) -> None:
        app = self.app
        app.editor_variant_var.set("1")
        app._populate_editor(3)
        app.update_idletasks()
        selected_id = app.variants[0][3]
        topic = self.bank.by_id[selected_id].topic
        current_ids = set(app.variants[0])
        self.assertTrue(app.candidate_ids)
        for question_id in app.candidate_ids:
            self.assertEqual(self.bank.by_id[question_id].topic, topic)
            self.assertNotIn(question_id, current_ids)

    def test_invalid_parameters_show_warning_and_keep_variants(self) -> None:
        app = self.app
        before = [list(variant) for variant in app.variants]

        app.target_var.set("abc")
        with mock.patch("exam_generator.gui.messagebox.showwarning") as warning:
            app._generate()
        warning.assert_called_once()
        self.assertEqual(warning.call_args.args[0], "Проверьте параметры")
        self.assertEqual(app.variants, before)

        app.target_var.set("7.5")
        with mock.patch("exam_generator.gui.messagebox.showwarning") as warning:
            app._generate()
        warning.assert_called_once()
        self.assertIn("от 1 до 5", warning.call_args.args[1])

        app.target_var.set("3.0")
        app.crossover_var.set("1.5")
        with mock.patch("exam_generator.gui.messagebox.showwarning") as warning:
            app._generate()
        warning.assert_called_once()
        self.assertIn("кроссовера", warning.call_args.args[1])

        app.crossover_var.set("0.85")
        app.seed_var.set("abc")
        with mock.patch("exam_generator.gui.messagebox.showwarning") as warning:
            app._generate()
        warning.assert_called_once()
        self.assertIn("Seed", warning.call_args.args[1])

    def test_bank_filters(self) -> None:
        app = self.app
        app.notebook.select(app.bank_tab)
        self.assertEqual(len(app.bank_tree.get_children()), 100)

        app.bank_topic_var.set("Базы данных")
        app.bank_difficulty_var.set("5")
        app._refresh_bank_table()
        self.assertEqual(len(app.bank_tree.get_children()), 3)
        self.assertIn("Показано: 3 из 100", app.bank_count_var.get())

        app.bank_topic_var.set("Все темы")
        app.bank_difficulty_var.set("Все")
        app.bank_search_var.set("python")
        self.assertEqual(len(app.bank_tree.get_children()), 20)

        app.bank_search_var.set("несуществующий запрос")
        self.assertEqual(len(app.bank_tree.get_children()), 0)

    def test_export_word_and_pdf_via_dialogs(self) -> None:
        app = self.app
        app.notebook.select(app.generation_tab)
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            for kind, filename, magic in (
                ("docx", "gui_export.docx", b"PK"),
                ("pdf", "gui_export.pdf", b"%PDF-"),
            ):
                target = tmp / filename
                with (
                    mock.patch(
                        "exam_generator.gui.filedialog.asksaveasfilename",
                        return_value=str(target),
                    ) as dialog,
                    mock.patch("exam_generator.gui.messagebox.showinfo") as info,
                ):
                    app._export(kind)
                dialog.assert_called_once()
                info.assert_called_once()
                self.assertTrue(target.is_file())
                self.assertTrue(target.read_bytes().startswith(magic))
                self.assertIn("Файл сохранён", app.status_var.get())

            # Отмена диалога не создаёт файл и не показывает ошибок.
            with mock.patch(
                "exam_generator.gui.filedialog.asksaveasfilename", return_value=""
            ):
                app._export("docx")
            self.assertEqual(app.status_var.get(), "Экспорт отменён.")

    def test_five_variants_and_difficulty_tab(self) -> None:
        app = self.app
        app.var_count_var.set("5")
        app.target_var.set("4.5")
        app.seed_var.set("42")
        app.generations_var.set("80")
        with mock.patch("exam_generator.gui.messagebox.showwarning"):
            app._generate()
        self.assertEqual(len(app.variants), 5)
        self.assertEqual(app.card_variants_value.cget("text"), "5 × 10")
        self.assertEqual(app.card_overlap_value.cget("text"), "0")
        self.assertEqual(len(app.diff_tree.get_children()), 5)
        self.assertEqual(len(app.uniq_tree.get_children()), 5)

        app.notebook.select(app.difficulty_tab)
        app.update_idletasks()
        app.update()
        self.assertEqual(len(app.diff_fig.axes), 2)
        self.assertTrue(all(axis.patches for axis in app.diff_fig.axes))


if __name__ == "__main__":
    unittest.main()
