@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_excel_addin.ps1" %*
if errorlevel 1 pause
