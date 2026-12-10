@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -c "import rapidocr_onnxruntime, customtkinter, mss, pynput, tkcalendar, googleapiclient" 2>nul || (
  echo Installing OCR / UI packages for the first run...
  python -m pip install -r requirements.txt
)
start "" pythonw ccv_app.pyw
