@echo off
title Swagging Gift Bot
echo --------------------------------------------------
echo           SWAGGING GIFT - ULTRA MODE
echo --------------------------------------------------
echo Checking requirements...
pip install -r requirements.txt
echo.
echo Starting Bot...
if exist "bot.py" (
    python bot.py
) else (
    if exist "server/bot.py" (
        python server/bot.py
    ) else (
        echo ERROR: bot.py not found!
    )
)
pause
