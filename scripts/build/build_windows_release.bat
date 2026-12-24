@echo off
setlocal enabledelayedexpansion
title VoltFlow POS - Build Windows Release Package
echo ========================================================
echo   Building VoltFlow POS Native Windows Installer (Tauri v2)
echo ========================================================
echo.

cd /d "%~dp0..\.."

REM 0. Verify Prerequisites
echo [0/4] Checking build environment...

where node >nul 2>&1
if !errorlevel! neq 0 (
    echo [ERROR] Node.js is required. Please install Node.js 18+.
    pause
    exit /b 1
)

where cargo >nul 2>&1
if !errorlevel! neq 0 (
    echo [ERROR] Rust / Cargo is required. Please install Rust from https://rustup.rs
    pause
    exit /b 1
)

set "PYTHON_EXE=python"
if exist "%~dp0..\..\backend\venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0..\..\backend\venv\Scripts\python.exe"
)
"%PYTHON_EXE%" --version >nul 2>&1
if !errorlevel! neq 0 (
    echo [ERROR] Python is required.
    pause
    exit /b 1
)

"%PYTHON_EXE%" -c "import PyInstaller" >nul 2>&1
if !errorlevel! neq 0 (
    echo [INFO] PyInstaller not detected. Installing PyInstaller...
    "%PYTHON_EXE%" -m pip install pyinstaller
    if !errorlevel! neq 0 (
        echo [ERROR] Failed to install PyInstaller.
        pause
        exit /b !errorlevel!
    )
)

set "NEED_NPM_INSTALL=0"
if not exist "node_modules\.bin\tauri.cmd" set "NEED_NPM_INSTALL=1"
if not exist "node_modules\.package-lock.json" set "NEED_NPM_INSTALL=1"
if "!NEED_NPM_INSTALL!"=="0" (
    node -e "const fs=require('fs'),p=require('./package.json'),l=fs.existsSync('./package-lock.json')?require('./package-lock.json').packages:null,i=require('./node_modules/.package-lock.json').packages;const deps=Object.assign({},p.dependencies,p.devDependencies);for(const k of Object.keys(deps)){if(fs.existsSync('node_modules/'+k+'/package.json')===false)process.exit(1);}if(l){for(const k of Object.keys(l)){if(k.startsWith('node_modules/')&&Boolean(l[k].optional)===false){if(i[k]&&i[k].version===l[k].version)continue;process.exit(1);}}}"
    if !errorlevel! neq 0 set "NEED_NPM_INSTALL=1"
)
if "!NEED_NPM_INSTALL!"=="1" (
    echo [INFO] Installing/syncing Node.js dependencies and Tauri CLI...
    call npm install
    if !errorlevel! neq 0 (
        echo [ERROR] Failed to install Node.js dependencies.
        pause
        exit /b !errorlevel!
    )
)

REM 1. Compile Frontend UI
echo.
echo [1/4] Compiling React frontend bundle...
call npm run build
if !errorlevel! neq 0 (
    echo [ERROR] Frontend build failed!
    pause
    exit /b !errorlevel!
)

REM 2. Freeze Backend Executable
echo.
echo [2/4] Freezing standalone Python backend...
set "PYINSTALLER_ONEFILE=1"
"%PYTHON_EXE%" "%~dp0..\..\backend\build_standalone.py"
if !errorlevel! neq 0 (
    echo [ERROR] PyInstaller freeze failed!
    pause
    exit /b !errorlevel!
)

REM 3. Stage Tauri Sidecar Binary
echo.
echo [3/4] Staging sidecar binary for Tauri...
"%PYTHON_EXE%" "%~dp0..\..\scripts\prepare_sidecar.py"
if !errorlevel! neq 0 (
    echo [ERROR] Sidecar staging failed!
    pause
    exit /b !errorlevel!
)

REM 4. Build Tauri Native Release Bundle (NSIS / MSI + Updater Signatures)
echo.
echo [4/4] Building Tauri Windows desktop installer...

if "%TAURI_SIGNING_PRIVATE_KEY%"=="" (
    if exist "%USERPROFILE%\.tauri\voltflow.key" (
        for /f "usebackq delims=" %%k in ("%USERPROFILE%\.tauri\voltflow.key") do (
            set "TAURI_SIGNING_PRIVATE_KEY=%%k"
        )
        set "TAURI_SIGNING_PRIVATE_KEY_PATH=%USERPROFILE%\.tauri\voltflow.key"
        if "%TAURI_SIGNING_PRIVATE_KEY_PASSWORD%"=="" set "TAURI_SIGNING_PRIVATE_KEY_PASSWORD=voltflowpos"
        echo [INFO] Detected Tauri signing key: %USERPROFILE%\.tauri\voltflow.key
    ) else (
        echo [WARNING] No Tauri updater signing key detected. Building without updater signature.
    )
)

if defined TAURI_SIGNING_PRIVATE_KEY (
    echo [INFO] Building Tauri NSIS installer with updater signature...
    call npm run tauri build -- --bundles nsis
) else (
    echo [INFO] Building Tauri NSIS installer without updater signature...
    call npm run tauri build -- --bundles nsis --config "{\"bundle\":{\"createUpdaterArtifacts\":false}}"
)
if !errorlevel! neq 0 (
    echo [ERROR] Tauri build failed!
    pause
    exit /b !errorlevel!
)

echo.
echo ========================================================
echo   SUCCESS: Windows Native Installer Built Successfully!
echo ========================================================
echo.
echo   Installer packages generated in:
echo   src-tauri\target\release\bundle\nsis\
echo   src-tauri\target\release\bundle\msi\
echo.
echo ========================================================
if "%CI%"=="" if "%NON_INTERACTIVE%"=="" pause
