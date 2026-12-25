@echo off
REM Build a single MORVEX.exe on any Windows machine. No admin rights needed.
REM Run this from the folder that contains python\, app\, weights\.
setlocal
cd /d "%~dp0"
python\python.exe -m pip install --no-warn-script-location pyinstaller
if errorlevel 1 goto fail
python\python.exe -m PyInstaller --noconfirm --onefile --windowed --name MORVEX ^
  --icon assets\morvex.ico ^
  --add-data "app;app" ^
  app\gui.py
if errorlevel 1 goto fail
echo.
echo Built: dist\MORVEX.exe
echo Copy it next to the weights\ folder; the exe still reads weights from there.
pause
exit /b 0
:fail
echo Build failed. See the messages above.
pause
exit /b 1
