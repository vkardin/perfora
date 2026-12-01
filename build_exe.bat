@echo off
setlocal
cd /d "%~dp0"
set VER=4.3.0
title Perfora %VER% - build

rem   build_exe.bat           folder build + installer (fast start, recommended)
rem   build_exe.bat onefile   one portable exe (slower start: it unpacks itself every time)
rem   build_exe.bat update    also refresh yt-dlp and PyInstaller first

set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY (where python >nul 2>&1 && set "PY=python")
if not defined PY goto :nopython
%PY% -c "import sys; print('Python', sys.version)" || goto :nopython

echo.
echo [1/4] Checking libraries...
%PY% -c "import PyInstaller, PySide6, yt_dlp, playwright, HdRezkaApi, bs4, imageio_ffmpeg, requests" >nul 2>&1 || (
  %PY% -m pip install pyinstaller PySide6 yt-dlp playwright HdRezkaApi beautifulsoup4 imageio-ffmpeg requests || goto :fail
)
if /i "%~1"=="update" %PY% -m pip install -U yt-dlp pyinstaller

set "PERFORA_ONEFILE="
if /i "%~1"=="onefile" set "PERFORA_ONEFILE=1"

echo.
echo [2/4] Building (a few minutes)...
rem No --clean: PyInstaller reuses its cache in "build", so rebuilds take a fraction of the time.
%PY% -m PyInstaller --noconfirm Perfora.spec || goto :fail

if defined PERFORA_ONEFILE goto :onefile

set "APPDIR=dist\Perfora-%VER%-win64"
if not exist "%APPDIR%\Perfora.exe" goto :fail

echo.
echo [3/4] Installer...
set "ISCC="
for %%I in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do if exist %%I set "ISCC=%%~I"
if defined ISCC (
  "%ISCC%" /Q /DMyVersion=%VER% /DSourceDir=%APPDIR% installer.iss && echo   Installer: Perfora-%VER%-setup.exe
) else (
  echo   Inno Setup 6 not found - installer skipped. The app folder works as is.
)

echo.
echo [4/4] Zip for sharing...
powershell -NoProfile -Command "Compress-Archive -Path '%APPDIR%' -DestinationPath 'dist\Perfora-%VER%-win64.zip' -Force" >nul 2>&1

echo.
echo DONE!
echo   App: %APPDIR%\Perfora.exe
start "" explorer /select,"%~dp0%APPDIR%\Perfora.exe"
pause
exit /b 0

:onefile
echo.
echo [3/4] Finishing...
set "OUT=Perfora-%VER%.exe"
rem The old exe may still be running, or the antivirus may be scanning the new one: retry a few times.
set /a TRIES=0
:rename
move /y "dist\Perfora.exe" "dist\%OUT%" >nul 2>&1 && goto :renamed
set /a TRIES+=1
if %TRIES% lss 5 (
  timeout /t 2 /nobreak >nul
  goto :rename
)
echo Could not replace dist\%OUT% - close the running Perfora and run the build again.
set "OUT=Perfora.exe"
:renamed
echo.
echo DONE!
echo   App: dist\%OUT%
start "" explorer /select,"%~dp0dist\%OUT%"
pause
exit /b 0

:nopython
echo.
echo Python not found (neither "py" nor "python" works in this console).
echo Install Python from python.org with "Add to PATH" checked, then run again.
pause
exit /b 1

:fail
echo.
echo BUILD FAILED - see the error text above.
pause
exit /b 1
