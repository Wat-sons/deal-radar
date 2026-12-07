@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs
"D:\Miniconda\python.exe" radar.py scan >> "logs\scan.log" 2>&1
if errorlevel 1 (
  echo [%date% %time%] exit=%errorlevel% >> "logs\scan.log"
)
