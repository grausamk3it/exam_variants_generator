"""Точка входа: Генератор вариантов экзаменационных вопросов.

Запуск из корня проекта (или из любой папки):

    python main.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DATA_FILE = PROJECT_ROOT / "data" / "questions.csv"


def _report(title: str, message: str) -> None:
    """Выводит сообщение в консоль и, если возможно, показывает окно с ошибкой."""

    try:
        print(f"{title}\n{message}", file=sys.stderr)
    except UnicodeEncodeError:
        sys.stderr.buffer.write(f"{title}\n{message}\n".encode("utf-8", "replace"))
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message)
        root.destroy()
    except Exception:
        pass


def main() -> int:
    try:
        from exam_generator.data_loader import DataValidationError, load_question_bank
    except ModuleNotFoundError as exc:  # pragma: no cover - зависит от окружения
        _report("Ошибка запуска", f"Не найден модуль: {exc.name}.")
        return 1

    try:
        bank = load_question_bank(DATA_FILE)
    except DataValidationError as exc:
        _report(
            "Ошибка в базе вопросов",
            f"Файл: {DATA_FILE}\n\n{exc}\n\n"
            "Исправьте CSV (ID, тема, сложность, текст; кодировка UTF-8) и запустите снова.",
        )
        return 2

    try:
        import tkinter as tk

        from exam_generator.gui import ExamApp
    except ImportError as exc:
        _report(
            "Не хватает зависимости",
            f"Не удалось загрузить интерфейс: {exc}\n\n"
            "Установите зависимости командой:\n    pip install -r requirements.txt",
        )
        return 1

    try:
        app = ExamApp(bank)
    except Exception as exc:  # noqa: BLE001 - показываем пользователю причину
        _report("Ошибка запуска интерфейса", str(exc))
        return 1

    try:
        app.mainloop()
    except tk.TclError as exc:  # pragma: no cover
        _report("Ошибка работы интерфейса", str(exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
