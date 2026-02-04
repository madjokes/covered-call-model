@echo off
cd /d "C:\Users\miked\OneDrive\Desktop\Covered call model"
"C:\Users\miked\OneDrive\Desktop\Covered call model\.venv\Scripts\python.exe" collect_multiple.py --tickers IHF SPY QQQ --min-oi 5 --delay 2
pause
