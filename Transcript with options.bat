@echo off
REM Drop audio or video files here to get a text file, choosing how speakers are shown.
"%~dp0app\run.cmd" --mode ask-transcript %*
