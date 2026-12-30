@echo off
rem Double-click to run Outpost on Windows. Keep this window open while you use it.
cd /d "%~dp0"
where git >nul 2>nul && git config core.hooksPath .githooks >nul 2>nul
py -3 -c "import sys; sys.exit(sys.version_info < (3, 7))" >nul 2>nul && goto py
python -c "import sys; sys.exit(sys.version_info < (3, 7))" >nul 2>nul && goto python
echo Outpost needs Python 3.7 or newer. Install it from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH". Then double-click this file again.
pause
exit /b 1
:py
py -3 -m outpost --open
goto end
:python
python -m outpost --open
:end
pause
