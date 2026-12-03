@echo off
REM Builds dist\RealWearController.exe — no administrator rights needed to build or run.
python -m pip install --user -r requirements.txt || exit /b 1
python -m PyInstaller --noconfirm --onefile --windowed --name RealWearController --add-data "ui;ui" main.py || exit /b 1
echo.
echo Done: dist\RealWearController.exe
