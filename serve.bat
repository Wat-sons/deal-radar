@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 报告网页：http://127.0.0.1:8765/   手机同 Wi-Fi：http://<本机IP>:8765/
"D:\Miniconda\python.exe" serve.py --lan
pause
