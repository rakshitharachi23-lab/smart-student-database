@echo off
cd /d "%~dp0"

if not exist "%~dp0certs\lan-ca.crt" (
  echo Start the website once to generate the local certificate first.
  pause
  exit /b 1
)

certutil.exe -user -addstore -f Root "%~dp0certs\lan-ca.crt"
if errorlevel 1 (
  echo Unable to trust the local certificate.
  pause
  exit /b 1
)

echo.
echo Local HTTPS certificate trusted for this Windows user.
echo Restart your browser and open https://127.0.0.1:5000
echo.
pause
