@echo off
rem Starts PuppetPresent with mouse control. Quit with q in the preview window.
"%~dp0PuppetPresent.exe" --live %*
if errorlevel 1 pause
