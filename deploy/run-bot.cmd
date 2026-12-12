@echo off
setlocal
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8

if not defined BOT_SCRIPT set BOT_SCRIPT=deadleaguebot.py
if not defined RESTART_DELAY set RESTART_DELAY=30
if not defined BOT_PYTHON set BOT_PYTHON=python

if not exist logs mkdir logs

:loop
echo Starting bot: %BOT_SCRIPT%
call :writelog "Starting bot: %BOT_SCRIPT%"
powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\watchdog.ps1" -Event start >nul 2>&1
"%BOT_PYTHON%" -u "%CD%\%BOT_SCRIPT%"
set RC=%ERRORLEVEL%
powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\watchdog.ps1" -Event exit -Code %RC% >nul 2>&1

if not "%RC%"=="3" goto checkstop
echo Another copy is already running. Not restarting.
call :writelog "Another copy is already running. Not restarting."
exit /b 3

:checkstop
if exist "deploy\STOP" goto stopfile
echo Bot stopped (exit code %RC%). Restarting in %RESTART_DELAY% seconds.
call :writelog "Bot stopped (exit code %RC%). Restarting in %RESTART_DELAY% seconds."
timeout /t %RESTART_DELAY% /nobreak >nul
goto loop

:stopfile
echo STOP file found: not restarting.
call :writelog "STOP file found: not restarting."
exit /b 0

:writelog
>> "logs\wrapper.log" echo %date% %time% %~1
goto :eof
