@echo off
rem Zar command: zar start | stop | on | off | status | ask "..." | enroll | voicetest | log
set "ZAR_HOME=%~dp0"
set "PY=%ZAR_HOME%..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%ZAR_HOME%.venv\Scripts\python.exe"
pushd "%ZAR_HOME%"
"%PY%" -m zar.cli %*
popd
