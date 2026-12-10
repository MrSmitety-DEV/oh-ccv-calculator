@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "ccv_app.pyw" (
  echo [!] ยังไม่ได้แตกไฟล์ zip
  echo     คลิกขวาที่ไฟล์ zip ^> Extract All แล้วเปิดไฟล์นี้จากโฟลเดอร์ที่แตกออกมา
  pause
  exit /b 1
)

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo [!] ไม่พบ Python ในเครื่อง
  echo     ติดตั้ง Python 3.12 จาก https://www.python.org/downloads/
  echo     ตอนติดตั้งให้ติ๊ก "Add python.exe to PATH"
  pause
  exit /b 1
)

%PY% -c "import rapidocr, onnxruntime, customtkinter, mss, pynput, tkcalendar, googleapiclient, google_auth_oauthlib, playwright, tzdata" >nul 2>nul
if errorlevel 1 (
  echo กำลังติดตั้งแพ็กเกจที่ต้องใช้ ครั้งแรกใช้เวลา 1-3 นาที...
  echo.
  %PY% -m pip install -r requirements.txt
  if errorlevel 1 goto pipfail
  %PY% -c "import rapidocr, onnxruntime, customtkinter, mss, pynput, tkcalendar, googleapiclient, google_auth_oauthlib, playwright, tzdata"
  if errorlevel 1 goto pipfail
)

rem run with a console once in debug mode: Run CCV Calculator.bat debug
if /i "%~1"=="debug" (
  %PY% ccv_app.pyw
  pause
  exit /b
)

for /f "delims=" %%i in ('%PY% -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"') do set "PYW=%%i"
if exist "%PYW%" (
  start "" "%PYW%" ccv_app.pyw
) else (
  start "" %PY% ccv_app.pyw
)
exit /b

:pipfail
echo.
echo [!] ติดตั้งแพ็กเกจไม่สำเร็จ ดู error ด้านบน
%PY% --version
echo     ถ้าเป็น Python 3.14 ขึ้นไป บางแพ็กเกจอาจยังไม่รองรับ ให้ลง Python 3.12 แทน
echo     แคปหน้าจอนี้ส่งให้ผู้พัฒนาได้
pause
exit /b 1
