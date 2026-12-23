@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python не найден в PATH. Установите Python 3.10+ и повторите запуск.
    pause
    exit /b 1
)

python main.py
if errorlevel 1 (
    echo.
    echo Приложение завершилось с ошибкой. Если не установлены зависимости, выполните:
    echo     pip install -r requirements.txt
    pause
)
