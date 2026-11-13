@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title RD Viral Studio - Servidor en tu PC
cd /d "%~dp0.."

echo.
echo ==========================================
echo    RD VIRAL STUDIO - preparando tu PC
echo    (no cierres esta ventana)
echo ==========================================
echo.

REM ---------- Python 3.10+ ----------
set "PY="
call :findpython
if not defined PY (
  echo [1/4] No encontre Python. Lo instalo con winget, espera unos minutos...
  where winget >nul 2>&1
  if errorlevel 1 (
    echo ERROR: tu Windows no tiene winget. Instala Python 3.12 desde https://www.python.org/downloads/
    echo        marcando "Add python.exe to PATH", y vuelve a abrir este archivo.
    pause
    exit /b 1
  )
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  call :refreshpath
  call :findpython
)
if not defined PY (
  echo ERROR: Python se instalo pero no lo veo todavia. Cierra esta ventana y abre de nuevo INICIAR-WINDOWS.bat
  pause
  exit /b 1
)
echo [1/4] Python listo: !PY!

REM ---------- FFmpeg (sin winget: carpeta tools del proyecto) ----------
set "ROOTDIR=%CD%"
ffmpeg -version >nul 2>&1
if not errorlevel 1 goto ffok
call :findlocalff
if not defined FFBIN (
  echo [2/4] Descargando FFmpeg, unos 100 MB, espera...
  powershell -NoProfile -ExecutionPolicy Bypass -File "!ROOTDIR!\home-server\get-ffmpeg.ps1" -Dest "!ROOTDIR!\tools"
  call :findlocalff
)
if not defined FFBIN (
  echo ERROR: no pude descargar FFmpeg. Revisa tu internet y abre otra vez INICIAR-WINDOWS.bat
  pause
  exit /b 1
)
set "PATH=%FFBIN%;%PATH%"
set "FFMPEG_LOCATION=%FFBIN%"
:ffok
echo [2/4] FFmpeg listo.

REM ---------- Entorno y dependencias ----------
if not exist ".venv\Scripts\python.exe" (
  echo [3/4] Creando entorno, solo la primera vez...
  "!PY!" -m venv .venv
  if errorlevel 1 (
    echo ERROR: no pude crear el entorno .venv
    pause
    exit /b 1
  )
)
set "VPY=%CD%\.venv\Scripts\python.exe"
echo [3/4] Instalando / actualizando librerias (yt-dlp al dia)...
"%VPY%" -m pip install --disable-pip-version-check -q --upgrade pip
"%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
  echo ERROR: fallo la instalacion. Revisa tu internet y vuelve a abrir el archivo.
  pause
  exit /b 1
)
"%VPY%" -m pip install --disable-pip-version-check -q --upgrade yt-dlp

REM ---------- Firewall (solo si es administrador) ----------
net session >nul 2>&1
if not errorlevel 1 (
  netsh advfirewall firewall delete rule name="Viral Clip 8741" >nul 2>&1
  netsh advfirewall firewall add rule name="Viral Clip 8741" dir=in action=allow protocol=TCP localport=8741 profile=private >nul 2>&1
  echo Regla de firewall agregada para el puerto 8741.
)

REM ---------- PIN de acceso (config.txt junto a start.bat) ----------
set "CFG=%ROOTDIR%\home-server\config.txt"
if not exist "%CFG%" (
  set /a "NEWPIN=(!random! * 32768 + !random!) %% 900000 + 100000"
  > "!CFG!" echo PIN=!NEWPIN!
  >> "!CFG!" echo PROJECT_DAYS=30
)
set "PIN="
for /f "usebackq tokens=1,* delims==" %%a in ("%CFG%") do if /i "%%a"=="PIN" set "PIN=%%b"

REM ---------- Link remoto gratis (Cloudflare quick tunnel) ----------
if not exist "%ROOTDIR%\tools" mkdir "%ROOTDIR%\tools"
set "CFEXE=%ROOTDIR%\tools\cloudflared.exe"
set "CFLOG=%ROOTDIR%\tools\cloudflared.log"
set "PUBLIC="
taskkill /im cloudflared.exe /f >nul 2>&1
if exist "%CFLOG%" del /q "%CFLOG%" >nul 2>&1
if exist "%ROOTDIR%\tools\public-url.txt" del /q "%ROOTDIR%\tools\public-url.txt" >nul 2>&1
if not exist "%CFEXE%" (
  echo [4/4] Descargando cloudflared para el link remoto...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; $ProgressPreference='SilentlyContinue'; try { Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile $env:CFEXE } catch { Write-Host 'No pude descargar cloudflared. Solo funcionara en tu Wi-Fi.' }"
)
if exist "%CFEXE%" (
  echo [4/4] Abriendo el link remoto, espera unos segundos...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath $env:CFEXE -ArgumentList 'tunnel','--no-autoupdate','--protocol','http2','--url','http://localhost:8741' -WindowStyle Hidden -RedirectStandardError $env:CFLOG -RedirectStandardOutput ($env:CFLOG + '.out')"
  for /f "usebackq delims=" %%u in (`powershell -NoProfile -Command "for($i=0;$i -lt 45;$i++){ if(Test-Path -LiteralPath $env:CFLOG){ $m = Select-String -LiteralPath $env:CFLOG -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -Last 1; if($m){ $m.Matches[0].Value; break } }; Start-Sleep -Seconds 1 }"`) do set "PUBLIC=%%u"
)
if defined PUBLIC > "%ROOTDIR%\tools\public-url.txt" echo %PUBLIC%
set "PUBWEB=no disponible ahora, usa la Wi-Fi"
if defined PUBLIC set "PUBWEB=%PUBLIC%/web.html"

REM ---------- IP de la PC ----------
set "LANIP="
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } | Sort-Object InterfaceMetric | Select-Object -First 1).IPAddress"`) do set "LANIP=%%i"
if not defined LANIP set "LANIP=TU_IP"

if "%MAX_DURATION_SEC%"=="" set "MAX_DURATION_SEC=0"
set "HOST=0.0.0.0"
set "PORT=8741"

cls
echo.
echo ##########################################################
echo #
echo #   RD VIRAL STUDIO ESTA ENCENDIDO
echo #
echo #   En tu celular abre Chrome y escribe:
echo #
echo #      http://!LANIP!:8741/web.html
echo #
echo #   (celular y PC en la MISMA Wi-Fi)
echo #
echo #   LINK PARA CUALQUIER CELULAR:
echo #      !PUBWEB!
echo #
echo #   PIN: !PIN!
echo #
echo ##########################################################
echo.
echo  Si Windows pregunta por el Firewall: marca "Redes privadas" y pulsa Permitir.
echo  El link remoto cambia cada vez que enciendes el servidor.
echo  Para apagar: cierra esta ventana.
echo.
start "" "http://localhost:8741/web.html"
"%VPY%" -m uvicorn app.main:app --host 0.0.0.0 --port 8741
taskkill /im cloudflared.exe /f >nul 2>&1
echo.
echo El servidor se detuvo.
pause
exit /b 0

:findpython
set "PY="
for %%c in (py python python3) do (
  if not defined PY (
    "%%c" -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY=%%c"
  )
)
if not defined PY (
  for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if not defined PY if exist "%%d\python.exe" set "PY=%%d\python.exe"
  )
)
exit /b 0

:findlocalff
set "FFBIN="
if exist "%ROOTDIR%\tools\ffmpeg\bin\ffmpeg.exe" set "FFBIN=%ROOTDIR%\tools\ffmpeg\bin"
if defined FFBIN exit /b 0
for /d %%d in ("%ROOTDIR%\tools\ffmpeg*") do if exist "%%d\bin\ffmpeg.exe" set "FFBIN=%%d\bin"
exit /b 0

:refreshpath
for /f "usebackq tokens=2,*" %%a in (`reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul ^| findstr /i "Path"`) do set "SYSP=%%b"
for /f "usebackq tokens=2,*" %%a in (`reg query "HKCU\Environment" /v Path 2^>nul ^| findstr /i "Path"`) do set "USRP=%%b"
set "PATH=!SYSP!;!USRP!;%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
call set "PATH=!PATH!"
exit /b 0
