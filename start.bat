@echo off
rem TEDDY: двойной клик запускает чат. Окно не закроется молча.
chcp 65001 >nul
set PYTHONUTF8=1
where python >nul 2>nul
if errorlevel 1 (
  echo Python не найден. Установи его с python.org - галочка "Add to PATH" обязательна.
  echo Потом запусти этот файл снова.
  pause
  exit /b 1
)
python "%~dp0start.py" %*
if errorlevel 1 (
  echo.
  echo Что-то пошло не так. Попробуй: python start.py doctor
  pause
)
