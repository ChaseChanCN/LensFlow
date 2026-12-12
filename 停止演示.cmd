@echo off
chcp 65001 >nul
title LensFlow - Stop Local Demo
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-demo.ps1" -Stop
if errorlevel 1 (
  echo Stop request failed. Check the startup window.
  pause
  exit /b 1
)
timeout /t 2 >nul
