@echo off
cd /d C:\Users\Chase\Desktop\LensFlow
".agentwork\design-system\p5-venv\Scripts\python.exe" -m scripts.m2_r1_preflight execute
echo This one-shot entry must not be retried after a connection has started.
pause
