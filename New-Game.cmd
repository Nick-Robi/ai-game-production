@echo off
setlocal DisableDelayedExpansion
python -B "%~dp0scripts\new_game.py" start
if errorlevel 1 pause
