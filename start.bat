@echo off
title Eye Care MS
echo ====================================================
echo   Eye Care MS — Ophthalmology Clinic
echo   Vision Exams . Eye Surgery . Patient Care
echo ====================================================
echo.
echo   Created by Karim Abdelaziz — 00201029927276
echo.
cd /d "%~dp0"

REM Run compiled binary if present
if exist "%~dp0ECMS.exe" (
    echo   Starting...
    start "" "%~dp0ECMS.exe"
    exit
)

REM Source mode
echo   Starting Python server...
start "" python run.py
