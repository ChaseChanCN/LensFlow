@echo off
setlocal
title LensFlow V3 - New H02 loopback browser tunnel
cd /d "%~dp0\..\.."
if not exist "docs\staging-deploy-v3\evidence\remote-deploy-02\grant.json" goto missing
if not exist "docs\staging-deploy-v3\evidence\remote-deploy-02\approval-reference.txt" goto missing
".agentwork\design-system\p5-venv\Scripts\python.exe" -m scripts.staging_deploy_v3.remote_session execute --mode watch --plan-id remote-deploy-02
set "LENSFLOW_SESSION_EXIT=%ERRORLEVEL%"
echo.
echo Tunnel ended. Do not retry this consumed connection budget.
pause
exit /b %LENSFLOW_SESSION_EXIT%
:missing
echo No exact NEW H02 deployment grant is installed. Nothing was connected.
pause
exit /b 2
