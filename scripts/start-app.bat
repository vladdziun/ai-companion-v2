@echo off
echo ========================================
echo    AI COMPANION - FULL STACK STARTUP
echo ========================================
echo.

REM Change to project root
cd /d "%~dp0.."

REM Check MongoDB
echo Checking MongoDB...
net start MongoDB >nul 2>&1
if %ERRORLEVEL% == 0 (
    echo ✅ MongoDB service started
) else (
    echo ⚠️  MongoDB may not be running. Attempting to start...
    echo If this fails, please run: .\scripts\setup-mongodb.bat
)

echo.
echo Starting Backend and Frontend services...
echo.

REM Start Backend using PowerShell for better process management
echo [1/2] Starting Backend (FastAPI)...
powershell -Command "Start-Process powershell -ArgumentList '-NoExit', '-Command', 'cd \"$pwd\backend\"; if (!(Test-Path ..\.venv)) { python -m venv ..\.venv }; ..\.venv\Scripts\Activate.ps1; pip install -q -r requirements.txt; Write-Host \"\"; Write-Host \"Backend running on http://localhost:8000\" -ForegroundColor Green; Write-Host \"API Docs: http://localhost:8000/docs\" -ForegroundColor Green; Write-Host \"\"; uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload' -WindowStyle Normal"

REM Wait for backend to start
echo Waiting for backend to initialize...
timeout /t 8 /nobreak >nul

REM Start Frontend
echo [2/2] Starting Frontend (React)...
cd frontend

REM Add Node.js to PATH
set "PATH=%PATH%;C:\Program Files\nodejs"

REM Check if dependencies are installed
if not exist "node_modules\" (
    echo Installing Node.js dependencies...
    npm install
)

echo.
echo ========================================
echo   SERVICES STARTING
echo ========================================
echo.
echo Backend:  http://localhost:8000 (running in separate window)
echo Frontend: http://localhost:3000 (starting in this window)
echo API Docs: http://localhost:8000/docs
echo.
echo Starting React development server...
echo.

REM Start frontend (this will keep terminal open)
npm start