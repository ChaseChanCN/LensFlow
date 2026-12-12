@echo off
setlocal
title LensFlow V3 - Approved loopback browser tunnel
cd /d "%~dp0\..\.."
if not exist "docs\staging-deploy-v3\evidence\remote-deploy-01\grant.json" goto missing
if not exist "docs\staging-deploy-v3\evidence\remote-deploy-01\approval-reference.txt" goto missing
".agentwork\design-system\p5-venv\Scripts\python.exe" -m scripts.staging_deploy_v3.remote_session execute --mode watch
set "LENSFLOW_SESSION_EXIT=%ERRORLEVEL%"
echo.
echo Tunnel ended. Do not retry this consumed connection budget.
pause
exit /b %LENSFLOW_SESSION_EXIT%
:missing
echo No exact H deployment grant is installed. Nothing was connected.
pause
exit /b 2
