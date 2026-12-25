@echo off
REM MORVEX portable launcher. No installer, no admin rights, no Python needed.
setlocal
cd /d "%~dp0"
if not exist "python\python.exe" goto nopython
if not exist "weights\model_bf16.ckpt" goto noweights
set MORVEX_SHIM=%~dp0app
set TRIPOSR_REPO=%~dp0app\tsr
set TRIPOSR_DIR=%~dp0weights
set MORVEX_MODELS=%~dp0weights
set PYTHONPATH=%~dp0app
start "" "python\pythonw.exe" "app\gui.py"
exit /b 0
:nopython
echo The python folder is missing. Unzip the whole MORVEX folder, not just part of it.
pause
exit /b 1
:noweights
echo The model weights are missing from the weights folder.
pause
exit /b 1
