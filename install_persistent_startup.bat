@echo off
setlocal
cd /d "%~dp0"

set "TASK_NAME=SmartStudentAnalytics"
set "W_SCRIPT=%SystemRoot%\System32\wscript.exe"
set "RUN_SCRIPT=%~dp0run_background.vbs"
set "TUNNEL_SCRIPT=%~dp0run_public_tunnel.vbs"

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$startup=[Environment]::GetFolderPath('Startup'); $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path $startup 'Smart Student Analytics.lnk')); $shortcut.TargetPath='%SystemRoot%\System32\wscript.exe'; $shortcut.Arguments='\"%RUN_SCRIPT%\"'; $shortcut.WorkingDirectory='%~dp0'; $shortcut.Save(); $tunnel=$shell.CreateShortcut((Join-Path $startup 'Smart Student Public Tunnel.lnk')); $tunnel.TargetPath='%SystemRoot%\System32\wscript.exe'; $tunnel.Arguments='\"%TUNNEL_SCRIPT%\"'; $tunnel.WorkingDirectory='%~dp0'; $tunnel.Save();"

start "" wscript.exe "%RUN_SCRIPT%"
start "" wscript.exe "%TUNNEL_SCRIPT%"

echo.
echo Smart Student Analytics and its public tunnel are set to start after Windows sign-in.
echo Local link: https://127.0.0.1:5000/login
echo Public link is saved in public_link.txt and may change if the tunnel restarts.
echo.
pause
