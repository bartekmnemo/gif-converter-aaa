@echo off
setlocal
cd /d "%~dp0"
call "%~dp0START.bat" --check
if not errorlevel 1 goto ready

where winget >nul 2>nul
if errorlevel 1 (
    echo WinGet is unavailable. See README.txt for manual installation.
    pause
    exit /b 1
)
echo Install missing components with Windows Package Manager.
echo This may download and install software from external publishers.
choice /M "Continue"
if errorlevel 2 exit /b 0
winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
if errorlevel 1 echo Check the Python installation message above.
winget install --id Gyan.FFmpeg -e --accept-package-agreements --accept-source-agreements
if errorlevel 1 echo Check the FFmpeg installation message above.
call "%~dp0START.bat" --check
if not errorlevel 1 goto ready

echo Open a new command window and run START.bat --check again.
echo If any components are still missing, see README.txt.
pause
exit /b 1

:ready
echo Run START.bat to open GIF Converter AAA.
pause
exit /b 0
