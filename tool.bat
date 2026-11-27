@echo off
rem Starts a small local web server for the design-check tool and opens it in your browser.
rem Close this window to stop the server.
cd /d "%~dp0tool"
start "" http://localhost:8001
python -m http.server 8001
