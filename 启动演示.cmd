@echo off
chcp 65001 >nul
title LensFlow - Local Demo
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-demo.ps1" %*
if errorlevel 1 (
  echo.
  echo LensFlow startup failed. Read the error above and .demo\logs.
  pause
  exit /b 1
)
