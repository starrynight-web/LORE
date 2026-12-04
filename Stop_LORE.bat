@echo off
title Stop LORE Enterprise
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Stop_LORE.ps1"
ping -n 3 127.0.0.1 >nul
exit /b %errorlevel%
