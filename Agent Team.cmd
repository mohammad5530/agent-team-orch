@echo off
rem Agent Team: double-click to open the dashboard.
rem Starts the dashboard server in the background if it is not running (and
rem builds the page the first time), then opens it in your browser.
rem To stop the server later:  "Agent Team.cmd" --stop
title Agent Team
where python >nul 2>nul
if errorlevel 1 (
  echo Python 3.9 or newer is needed and was not found on PATH.
  pause
  exit /b 1
)
python "%~dp0team.py" app %*
if errorlevel 1 pause
