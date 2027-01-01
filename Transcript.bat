@echo off
REM Drop audio or video files here to get a text file of who said what, with names.
"%~dp0app\run.cmd" --mode transcript %*
