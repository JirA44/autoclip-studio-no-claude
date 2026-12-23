@echo off
rem ACS desktop launcher (no Claude required).
rem If the UI already answers HTTP 200, open the browser only.
rem Otherwise start the server in the background, wait for HTTP 200, then open.
rem Logs: D:\Temp\acs-launch.log and D:\Temp\acs-server.log
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "HOST=127.0.0.1"
set "PORT=8010"
if exist ".env" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do (
    if /I "%%~A"=="PORT" if not "%%~B"=="" set "PORT=%%~B"
    if /I "%%~A"=="HOST" if not "%%~B"=="" set "HOST=%%~B"
  )
)

set "PORT=%PORT: =%"
set "HOST=%HOST: =%"
if /I "%HOST%"=="0.0.0.0" set "HOST=127.0.0.1"
if /I "%HOST%"=="localhost" set "HOST=127.0.0.1"
set "URL=http://%HOST%:%PORT%/"

set "OPEN_BROWSER=1"
echo %*| findstr /I /C:"--no-browser" >nul && set "OPEN_BROWSER=0"

if not exist "D:\Temp" mkdir "D:\Temp" >nul 2>&1
set "LAUNCHLOG=D:\Temp\acs-launch.log"
set "SERVERLOG=D:\Temp\acs-server.log"
>>"%LAUNCHLOG%" echo [%DATE% %TIME%] ACS launch cwd=%CD% url=%URL%

call :probe
if "!HTTP!"=="200" (
  >>"%LAUNCHLOG%" echo [%DATE% %TIME%] already up HTTP 200
  echo ACS already running: %URL%
  if "%OPEN_BROWSER%"=="1" start "" "%URL%"
  exit /b 0
)

call :listening
if "!LISTEN!"=="1" (
  >>"%LAUNCHLOG%" echo [%DATE% %TIME%] port %PORT% listening but HTTP !HTTP! - waiting, no second instance
  echo ACS port %PORT% is busy, waiting for HTTP 200 ...
  call :waithttp 25
  if "!HTTP!"=="200" (
    if "%OPEN_BROWSER%"=="1" start "" "%URL%"
    exit /b 0
  )
  >>"%LAUNCHLOG%" echo [%DATE% %TIME%] FAIL half-dead listener on %PORT% HTTP !HTTP!
  echo ACS is not responding on %URL%. See %LAUNCHLOG% and %SERVERLOG%.
  exit /b 1
)

>>"%LAUNCHLOG%" echo [%DATE% %TIME%] starting background server
echo Starting ACS in the background ...
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "Start-Process -FilePath 'cmd.exe' -WorkingDirectory '%CD%' -WindowStyle Hidden -ArgumentList '/c start.cmd --no-browser >> D:\Temp\acs-server.log 2>&1'"
if errorlevel 1 (
  >>"%LAUNCHLOG%" echo [%DATE% %TIME%] FAIL Start-Process
  echo Could not start ACS. See %LAUNCHLOG%.
  exit /b 1
)

call :waithttp 90
if "!HTTP!"=="200" (
  >>"%LAUNCHLOG%" echo [%DATE% %TIME%] started HTTP 200
  echo ACS ready: %URL%
  if "%OPEN_BROWSER%"=="1" start "" "%URL%"
  exit /b 0
)

>>"%LAUNCHLOG%" echo [%DATE% %TIME%] FAIL timeout HTTP !HTTP!
echo ACS did not become ready on %URL%. See %SERVERLOG%.
exit /b 1

:probe
set "HTTP=000"
where curl.exe >nul 2>&1
if errorlevel 1 goto :probe_ps
for /f "delims=" %%C in ('curl.exe -s -m 2 -o NUL -w "%%{http_code}" "%URL%" 2^>nul') do set "HTTP=%%C"
if not defined HTTP set "HTTP=000"
if "!HTTP!"=="" set "HTTP=000"
goto :eof

:probe_ps
for /f "delims=" %%C in ('powershell -NoProfile -Command "try { (Invoke-WebRequest -Uri '%URL%' -UseBasicParsing -TimeoutSec 2).StatusCode } catch { '000' }"') do set "HTTP=%%C"
goto :eof

:listening
set "LISTEN=0"
netstat -ano | findstr /C:":%PORT% " | findstr /I "LISTENING" >nul && set "LISTEN=1"
goto :eof

:waithttp
set /a "_LEFT=%~1"
:waitloop
call :probe
if "!HTTP!"=="200" goto :eof
if !_LEFT! LEQ 0 goto :eof
set /a "_LEFT-=1"
ping -n 2 127.0.0.1 >nul
goto :waitloop
