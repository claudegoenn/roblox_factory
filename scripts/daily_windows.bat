@echo off
REM Windows Task Scheduler: run this once a day (e.g. 08:00) to make the day's videos.
REM Add --publish to also queue them (only works when auto_publish: true in config.yaml).
cd /d "%~dp0\.."
python run.py daily >> data\daily.log 2>&1
