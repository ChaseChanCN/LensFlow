@echo off
title LensFlow V3 - Approved read-only SSH preflight
cd /d "C:\Users\Chase\Desktop\LensFlow"
"C:\Users\Chase\Desktop\LensFlow\.agentwork\design-system\p5-venv\Scripts\python.exe" -m scripts.staging_deploy_v3.native_preflight execute --grant "C:\Users\Chase\Desktop\LensFlow\docs\staging-deploy-v3\evidence\preflight-grant.json" --human-reference "current-chat:user-reply:call_2cc0bc65109445349540d7689bda1a22:question0"
echo.
echo Preflight finished. No automatic retry is permitted.
pause
