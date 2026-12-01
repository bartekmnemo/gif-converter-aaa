@echo off
setlocal
cd /d "%~dp0"
set "PY_EXE=py"
set "PY_ARGS=-3"
call :check_python
if not errorlevel 1 goto found

set "PY_EXE=python"
set "PY_ARGS="
call :check_python
if not errorlevel 1 goto found

if defined LOCALAPPDATA (
    for /d %%P in ("%LOCALAPPDATA%\Python\pythoncore-3.*" "%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if exist "%%~fP\python.exe" (
            set "PY_EXE=%%~fP\python.exe"
            call :check_python
            if not errorlevel 1 goto found
        )
    )
)
echo Python 3.9+ with Tkinter is required. Run INSTALL.bat.
if /i not "%~1"=="--check" pause
exit /b 1

:found
if /i "%~1"=="--check" (
    "%PY_EXE%" %PY_ARGS% -B -c "from gif_engine import executable; import sys; sys.exit(0 if executable('ffmpeg') and executable('ffprobe') else 2)"
    if errorlevel 1 echo FFmpeg or FFprobe is unavailable.
    if errorlevel 1 exit /b 2
    echo Python, Tkinter, FFmpeg and FFprobe are available.
    exit /b 0
)
"%PY_EXE%" %PY_ARGS% -B "%~dp0gif_converter.py" %*
if errorlevel 1 (
    pause
    exit /b 1
)
exit /b 0

:check_python
"%PY_EXE%" %PY_ARGS% -B -c "import tkinter, sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
exit /b %errorlevel%
