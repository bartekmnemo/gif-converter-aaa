@echo off
setlocal
where winget >nul 2>nul
if errorlevel 1 (
    echo WinGet is unavailable. Download FFmpeg from https://ffmpeg.org/download.html
    echo Put ffmpeg.exe and ffprobe.exe next to GIFConverterAAA.exe.
    pause
    exit /b 1
)
echo Install FFmpeg and FFprobe from the Gyan.FFmpeg WinGet package.
echo This requires Internet access. The converter works offline after setup.
choice /M "Continue"
if errorlevel 2 exit /b 0
winget install --id Gyan.FFmpeg --exact --source winget --accept-package-agreements --accept-source-agreements
if errorlevel 1 (
    echo If WinGet reports an error, check the message above or install FFmpeg manually.
    pause
    exit /b 1
)
echo Restart GIF Converter AAA.
pause
