@echo off
rem TEDDY: zapusk dlya Windows. Bez ustanovki eshe chego-to.
chcp 866 >nul
set PYTHONUTF8=1
python -c "import sys" >nul 2>nul
if errorlevel 1 (
  echo Python ne nayden. Ustanovi ego s python.org - galochka Add to PATH obyazatelna.
  echo Zachem? Smotri fail README.txt.
  pause
  exit /b 1
)
python "%~dp0start.py" %*
set "CODE=%ERRORLEVEL%"
if %CODE% neq 0 (
  echo.
  echo Chto-to poshlo ne tak. Poprobuy: python start.py doctor
  pause
)
exit /b %CODE%