
@echo off
setlocal

set "PROJECT_ROOT=%~dp0"
cd /d "%PROJECT_ROOT%"

if not exist "%PROJECT_ROOT%.venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found.
    echo Run setup.bat first.
    exit /b 1
)

if not exist "%PROJECT_ROOT%backend\alembic.ini" (
    echo [ERROR] Alembic configuration not found.
    exit /b 1
)

echo.
echo ==========================================
echo OptiFreight AI - Database Migration
echo ==========================================
echo.
echo WARNING: Pending migrations will modify PostgreSQL.
echo Ensure you have a verified database backup.
echo.

set /p CONFIRM=Type APPLY to continue:

if /I not "%CONFIRM%"=="APPLY" (
    echo Migration cancelled.
    exit /b 0
)

cd /d "%PROJECT_ROOT%backend"

set "PYTHONPATH=%PROJECT_ROOT%backend"

"%PROJECT_ROOT%.venv\Scripts\python.exe" -m alembic -c alembic.ini upgrade head

if errorlevel 1 (
    echo.
    echo [ERROR] Database migration failed.
    exit /b 1
)

echo.
echo [SUCCESS] Database migrations completed.
exit /b 0
