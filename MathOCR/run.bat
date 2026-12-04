@echo off
REM ==========================================================
REM  MathOCR - start the whole application (backend + website)
REM  Double-click this file. The first time, it runs setup.bat
REM  automatically. The website opens at http://127.0.0.1:8000
REM  The first model start downloads about 7.5 GB (GPU or 16 GB+ RAM only).
REM ==========================================================
cd /d "%~dp0backend"
if not exist ".venv\mathocr_installed.txt" (
    echo First start: installing MathOCR. This happens only once.
    call "%~dp0setup.bat" auto || exit /b 1
    cd /d "%~dp0backend"
)
call .venv\Scripts\activate.bat || (echo Run setup.bat first. & pause & exit /b 1)
echo.
echo MathOCR is starting. Keep this window open; close it to stop the server.
echo Website: http://127.0.0.1:8000     API docs: http://127.0.0.1:8000/docs
echo.
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8000"
python -m uvicorn main:app --host 127.0.0.1 --port 8000
pause
