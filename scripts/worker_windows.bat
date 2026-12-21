@echo off
REM Windows Task Scheduler: run this every 15 minutes to post queued videos when they are due.
cd /d "%~dp0\.."
python run.py worker >> data\worker.log 2>&1
