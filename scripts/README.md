# AI Companion Startup Scripts

This directory contains various scripts to help you start the AI Companion application easily.

## Available Scripts

### 🚀 Quick Start (Recommended)

**Windows:**
```bash
.\scripts\start-dev.bat
```

**Cross-Platform:**
```bash
./scripts/start-all.sh
```

### 📋 Individual Service Scripts

**Backend Only:**
```bash
.\scripts\start-backend.bat    # Windows
./scripts/start-backend.sh     # Unix/Linux/Mac
```

**Frontend Only:**
```bash
.\scripts\start-frontend.bat   # Windows  
./scripts/start-frontend.sh    # Unix/Linux/Mac
```

### 🪟 Advanced Windows Scripts

**Separate Windows (PowerShell):**
```powershell
.\scripts\start-all.ps1
```

**Separate Command Windows:**
```bash
.\scripts\start-all.bat
```

## What Each Script Does

### `start-dev.bat` ⭐ (Recommended)
- **Best for development**
- Starts backend in background
- Starts frontend in current terminal
- Single terminal window
- Easy to stop with Ctrl+C

### `start-all.ps1` / `start-all.bat`
- Starts each service in separate windows
- Better for monitoring individual services
- Services continue running after closing main script

### Individual Scripts
- `start-backend.*` - Only starts the FastAPI backend server
- `start-frontend.*` - Only starts the React development server

## Service URLs

Once started, access your services at:

- **Frontend:** http://localhost:3000
- **Backend API:** http://localhost:8000  
- **API Documentation:** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health

## Requirements

**Backend:**
- Python 3.8+ installed
- Virtual environment will be created automatically
- Dependencies installed automatically

**Frontend:**
- Node.js installed (scripts will try to find it in standard locations)
- npm dependencies installed automatically

## Troubleshooting

**Node.js not found:**
- Ensure Node.js is installed and in your PATH
- Or manually add to PATH: `set PATH=%PATH%;C:\Program Files\nodejs`

**Python not found:**
- Ensure Python 3.8+ is installed and in your PATH
- Try `python3` instead of `python` on some systems

**Port conflicts:**
- Backend runs on port 8000
- Frontend runs on port 3000  
- Make sure these ports are available

## Development Tips

- Use `start-dev.bat` for daily development
- Backend auto-reloads on code changes (uvicorn --reload)
- Frontend auto-reloads on code changes (React hot reload)
- Both services support live development workflow