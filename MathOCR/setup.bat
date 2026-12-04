@echo off
REM ==========================================================
REM  MathOCR - one-time setup (Windows)
REM  Uses a Python version that PyTorch supports (3.10 - 3.13),
REM  even if a newer Python is the default "python" command.
REM  "setup.bat auto" is used by run.bat (no pause when it works).
REM ==========================================================
setlocal
cd /d "%~dp0backend"

echo [1/3] Looking for Python 3.10 - 3.13 ...
set "PY="
for %%V in (3.12 3.11 3.10 3.13) do call :try_launcher %%V
for %%P in ("%USERPROFILE%\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe" "%ProgramData%\anaconda3\python.exe" "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "python") do call :try_exe %%P
if not defined PY (
    echo No suitable Python found. Install Python 3.12 from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH", then run this again.
    goto :error
)
%PY% --version

echo [2/3] Creating the Python virtual environment (backend\.venv) ...
%PY% -m venv .venv || goto :error
call .venv\Scripts\activate.bat || goto :error

echo [3/3] Installing packages (PyTorch is large; this can take 5-15 minutes) ...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt || goto :error
echo ok> .venv\mathocr_installed.txt

echo.
echo Setup finished. Double-click run.bat to start MathOCR.
if /i not "%~1"=="auto" pause
exit /b 0

:error
echo.
echo Setup failed. Read the error message above.
pause
exit /b 1

REM ---- helpers: set PY to the first Python whose version is 3.10 - 3.13 ----
:try_launcher
if defined PY exit /b 0
py -%1 -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1 && set "PY=py -%1"
exit /b 0

:try_exe
if defined PY exit /b 0
"%~1" -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1 && set PY="%~1"
exit /b 0
