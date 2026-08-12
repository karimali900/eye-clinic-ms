@echo off
REM =====================================================
REM  Build ECMS — Eye Care Management System
REM  Created by Karim Abdelaziz — 00201029927276
REM =====================================================
title Building ECMS Package...

set DIR=%~dp0
cd /d "%DIR%"

REM ── Check / install Python ──
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [PYTHON NOT FOUND]
    if exist "python-3.12.9-amd64.exe" (
        echo Installing bundled Python 3.12.9...
        echo This requires administrator privileges.
        start /wait "" "python-3.12.9-amd64.exe" /quiet InstallAllUsers=1 PrependPath=1 Include_test=0
        echo.
        echo Refreshing PATH...
        for /f "tokens=*" %%p in ('where python 2^>nul') do set PYTHON_CMD=%%p
        if not defined PYTHON_CMD (
            echo [ERROR] Python installation may have failed.
            echo Try running this script as Administrator.
            pause
            exit /b 1
        )
    ) else (
        echo [ERROR] Python 3 is required.
        echo Download Python 3.12.9 from:
        echo   https://www.python.org/ftp/python/3.12.9/python-3.12.9-amd64.exe
        echo Save the installer as "python-3.12.9-amd64.exe" in this folder,
        echo or install Python manually with "Add Python to PATH" checked.
        echo.
        pause
        exit /b 1
    )
)

echo.
echo ^>^> Installing build dependencies...
pip install pyinstaller

echo.
echo ^>^> Installing required Python packages...
pip install fastapi uvicorn passlib python-jose pydantic websockets python-multipart scikit-learn pandas numpy pytesseract pillow

echo.
echo ^>^> Building executable with PyInstaller...
pyinstaller --clean --noconfirm --onefile --windowed ^
  --name "ECMS" ^
  --add-data "data;data" ^
  --hidden-import passlib.handlers.pbkdf2_sha256 ^
  --hidden-import passlib.handlers.sha2_crypt ^
  --hidden-import uvicorn ^
  --hidden-import uvicorn.logging ^
  --hidden-import uvicorn.loops.auto ^
  --hidden-import uvicorn.protocols.http.auto ^
  --hidden-import uvicorn.protocols.websockets.auto ^
  --hidden-import uvicorn.middleware.asgi2 ^
  --hidden-import uvicorn.middleware.wsgi ^
  --hidden-import uvicorn.lifespan.on ^
  --hidden-import fastapi ^
  --hidden-import pydantic ^
  --hidden-import starlette.middleware.cors ^
  --hidden-import websockets ^
  --hidden-import websockets.legacy.client ^
  --hidden-import websockets.legacy.server ^
  --hidden-import httptools ^
  --hidden-import database ^
  --hidden-import multipart ^
  --hidden-import multipart.multipart ^
  --hidden-import sklearn ^
  --hidden-import sklearn.ensemble ^
  --hidden-import sklearn.tree ^
  --hidden-import sklearn.preprocessing ^
  --hidden-import pandas ^
  --hidden-import numpy ^
  --exclude-module tkinter ^
  --exclude-module matplotlib ^
  --exclude-module scipy ^
  --hidden-import PIL ^
  --hidden-import pytesseract ^
  run.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ====================================================
    echo  BUILD FAILED!
    echo  Check the error messages above.
    echo ====================================================
    echo.
    echo  Common Windows fixes:
    echo   1. Install Python from python.org (not Microsoft Store)
    echo   2. Check "Add Python to PATH" during install
    echo   3. Run Command Prompt as Administrator
    echo   4. If numpy fails: pip install numpy --prefer-binary
    echo.
    pause
    exit /b 1
)

echo.
echo ^>^> Copying data files...
if not exist "dist\data" mkdir "dist\data"
xcopy /E /I /Y "data" "dist\data"
copy "start.bat" "dist\start.bat"
copy "README.txt" "dist\README.txt"
if exist "python-3.12.9-amd64.exe" (
    copy "python-3.12.9-amd64.exe" "dist\python-3.12.9-amd64.exe"
    echo [OK] Python installer copied to dist\
)

echo.
echo ====================================================
echo  BUILD COMPLETE!
echo  Output: dist\ECMS.exe
echo  Size:
dir "dist\ECMS.exe"
echo ====================================================
echo.
echo  Created by Karim Abdelaziz
echo  00201029927276
echo.
pause
