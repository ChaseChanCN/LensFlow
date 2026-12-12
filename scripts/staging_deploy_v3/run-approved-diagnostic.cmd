@echo off
setlocal
title LensFlow V3 - Approved read-only service diagnostic
cd /d "%~dp0\..\.."
if not exist "docs\staging-deploy-v3\evidence\service-diagnostics-01\diagnostic-grant.json" goto missing
if not exist "docs\staging-deploy-v3\evidence\service-diagnostics-01\diagnostic-human-reference.txt" goto missing
if not exist ".agentwork\design-system\p5-venv\Scripts\python.exe" goto missing_python
".agentwork\design-system\p5-venv\Scripts\python.exe" -m scripts.staging_deploy_v3.native_diagnostic execute --grant "docs\staging-deploy-v3\evidence\service-diagnostics-01\diagnostic-grant.json" --human-reference-file "docs\staging-deploy-v3\evidence\service-diagnostics-01\diagnostic-human-reference.txt"
set "DIAGNOSTIC_EXIT=%ERRORLEVEL%"
echo.
echo Diagnostic finished. No automatic retry is permitted.
pause
exit /b %DIAGNOSTIC_EXIT%
:missing
echo No fresh diagnostic authorization has been installed. Nothing was connected.
echo Ask the operator to record the NEW approved scope and reference. Do not run the old preflight CMD.
pause
exit /b 2
:missing_python
echo The reviewed local Python runtime is missing. Nothing was connected.
pause
exit /b 2
