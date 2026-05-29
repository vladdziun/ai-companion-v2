@echo off
echo ========================================
echo    AI COMPANION - SETUP CHECKER
echo ========================================
echo.

echo Checking MongoDB installation...
mongod --version >nul 2>&1
if %ERRORLEVEL% == 0 (
    echo ✅ MongoDB is installed
) else (
    echo ❌ MongoDB is not installed or not in PATH
    echo.
    echo Please install MongoDB Community Edition:
    echo https://www.mongodb.com/try/download/community
    echo.
    echo Or install via winget:
    echo winget install MongoDB.Server
    pause
    exit /b 1
)

echo.
echo Starting MongoDB service...
net start MongoDB 2>nul
if %ERRORLEVEL% == 0 (
    echo ✅ MongoDB service started
) else (
    echo ⚠️  MongoDB service may already be running or needs manual start
    echo Try running: net start MongoDB
)

echo.
echo ✅ Setup check complete!
echo You can now start the AI Companion application.
echo.
pause