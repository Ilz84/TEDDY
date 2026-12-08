@echo off
setlocal
rem TEDDY: zapusk dlya Windows. Bez ustanovki eshe chego-to.
set PYTHONUTF8=1
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 9)" >nul 2>nul
if errorlevel 1 (
  echo Python ne nayden ili slishkom staryy. Nuzhen Python 3.10+ s python.org.
  echo Galochka Add to PATH pri ustanovke obyazatelna. Smotri README.txt.
  if not defined CI pause
  exit /b 1
)
python "%~dp0start.py" %*
set "CODE=%ERRORLEVEL%"
if %CODE% neq 0 (
  echo.
  echo Chto-to poshlo ne tak. Poprobuy: python start.py doctor
  if not defined CI pause
)
exit /b %CODE%