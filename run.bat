@echo off
REM MORVEX launcher for the portable Windows bundle.
REM Expects this folder layout: python\  app\  weights\  output\
setlocal
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo Portable python folder not found. See README.
  pause
  exit /b 1
)
if not exist "weights\model_bf16.ckpt" (
  echo Weights missing. Run: python\python.exe app\download_weights.py weights
  pause
  exit /b 1
)
"python\python.exe" "app\gui.py"
if errorlevel 1 pause
