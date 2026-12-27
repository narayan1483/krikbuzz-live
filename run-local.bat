@echo off
setlocal
cd /d "%~dp0"
if not exist ".env" copy ".env.example" ".env" >nul
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto failed
)
call ".venv\Scripts\activate.bat"
python -m pip install -r backend\requirements.txt
if errorlevel 1 goto failed
if not exist "frontend\dist\index.html" (
    pushd frontend
    call npm ci
    if errorlevel 1 goto failed
    call npm run build
    if errorlevel 1 goto failed
    popd
)
echo.
echo Krikbuzz Live: http://localhost:8000
echo API documentation: http://localhost:8000/docs
echo Keep this window open while using the app.
echo Open http://localhost:8000 in your browser once Uvicorn is running.
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
goto end
:failed
echo Setup failed. Check Python 3.11+ and internet connection.
pause
:end
