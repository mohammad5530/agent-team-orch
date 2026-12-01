@echo off
rem Windows shim so agents and people can type: team <command>
if defined TEAM_PYTHON goto usepy
python "%~dp0team.py" %*
exit /b %errorlevel%
:usepy
"%TEAM_PYTHON%" "%~dp0team.py" %*
exit /b %errorlevel%
