@echo off
REM  MathOCR - run the automated tests (no model download needed)
cd /d "%~dp0backend"
call .venv\Scripts\activate.bat || (echo Run setup.bat first. & pause & exit /b 1)
pytest -v
pause
