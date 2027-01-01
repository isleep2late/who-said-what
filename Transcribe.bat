@echo off
setlocal
REM Drag and drop one or more audio/video files onto this .bat file.
REM For a video it asks whether you want a transcript, a subtitled video, or both.
REM Results are saved next to each file as NAME_transcript.txt and NAME_subtitled.mp4
REM
REM Optional: set SPEAKERS below to the exact number of people if you know it (more accurate).
REM Leave at 0 to auto-detect.
set SPEAKERS=0
REM Model size: tiny, base, small, medium, large-v3  (bigger = slower but more accurate)
set MODEL=small
REM What to make: ask, transcript, subtitles, both
set MODE=ask

set "HERE=%~dp0"
set "VENV=%HERE%.transcriber-env"

if "%~1"=="" (
    echo Drag and drop audio or video files onto this file to transcribe them.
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

"%VENV%\Scripts\python.exe" "%HERE%transcribe.py" %* --speakers %SPEAKERS% --model %MODEL% --mode %MODE%

echo.
echo Done.
pause
