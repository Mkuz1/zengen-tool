@echo off
REM Builds dist\RealWearController.exe (needs Python 3.10+ from python.org on Windows)
python -m pip install --upgrade pyinstaller || exit /b 1
python -m PyInstaller --noconfirm --onefile --windowed --name RealWearController main.py || exit /b 1
echo.
echo Done: dist\RealWearController.exe
