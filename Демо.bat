@echo off
cd /d "%~dp0"
if exist Expenses.exe (
    start "" "Expenses.exe" --demo
) else (
    python main.py --demo
)
