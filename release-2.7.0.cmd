@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0release-2.7.0.ps1" %*
if errorlevel 1 pause
