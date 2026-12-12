@echo off
setlocal
title LensFlow V3 - Approved read-only Engine resources
cd /d "%~dp0\..\.."
if not exist "docs\staging-deploy-v3\evidence\engine-resources-02\diagnostic-grant.json" goto missing
if not exist "docs\staging-deploy-v3\evidence\engine-resources-02\diagnostic-human-reference.txt" goto missing
".agentwork\design-system\p5-venv\Scripts\python.exe" -m scripts.staging_deploy_v3.native_engine_resources_02 execute --grant "docs\staging-deploy-v3\evidence\engine-resources-02\diagnostic-grant.json" --human-reference-file "docs\staging-deploy-v3\evidence\engine-resources-02\diagnostic-human-reference.txt"
set "LENSFLOW_INVENTORY_EXIT=%ERRORLEVEL%"
echo.
if exist "docs\staging-deploy-v3\evidence\engine-resources-02\diagnostic-connection-start.json" goto attempted
echo Local validation stopped before the connection start record. No SSH attempt was recorded.
goto done
:attempted
echo The single connection budget has been used. Do not run this entry again.
:done
pause
exit /b %LENSFLOW_INVENTORY_EXIT%
:missing
echo No new Engine resources authorization is installed. Nothing was connected.
pause
exit /b 2
