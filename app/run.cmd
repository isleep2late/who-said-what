@echo off
setlocal
REM Used by the .bat files in the folder above: sets up Python on first use, then runs transcribe.py.
REM
REM Exact number of people talking, if it is always the same (more accurate). 0 = auto-detect.
set SPEAKERS=0
REM Model size: tiny, base, small, medium, large-v3  (bigger = slower but more accurate)
set MODEL=small

set "HERE=%~dp0"
set "VENV=%HERE%..\.transcriber-env"

if "%~3"=="" (
    echo Drag and drop your files onto the .bat file instead of opening it.
    pause
    exit /b
)

if not exist "%VENV%\Scripts\python.exe" (
    echo First run: setting up, this downloads about 1 GB and takes a few minutes...
    where py >nul 2>nul && (py -3 -m venv "%VENV%") || (python -m venv "%VENV%")
    if not exist "%VENV%\Scripts\python.exe" (
        echo.
        echo Could not find Python. Install it from https://www.python.org/downloads/
        echo and tick "Add python.exe to PATH" during install, then try again.
        pause
        exit /b 1
    )
    "%VENV%\Scripts\python.exe" -m pip install --upgrade pip
    "%VENV%\Scripts\python.exe" -m pip install torch torchaudio faster-whisper speechbrain scikit-learn av imageio-ffmpeg
    if errorlevel 1 (
        echo Setup failed. See the messages above.
        rmdir /s /q "%VENV%"
        pause
        exit /b 1
    )
)

REM Setups from before subtitles were added lack this one package.
if not exist "%VENV%\Lib\site-packages\imageio_ffmpeg" "%VENV%\Scripts\python.exe" -m pip install imageio-ffmpeg

"%VENV%\Scripts\python.exe" "%HERE%transcribe.py" --speakers %SPEAKERS% --model %MODEL% %*

echo.
if errorlevel 1 (echo Finished with errors. See the messages above.) else (echo Done.)
pause
