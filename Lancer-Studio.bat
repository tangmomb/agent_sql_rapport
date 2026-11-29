@echo off
setlocal
pushd "%~dp0" || exit /b 1

if not exist ".env" (
    echo Le fichier .env est introuvable. Renseigne les cles du projet dans ce fichier.
    goto :echec
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" scripts\serve_studio.py --env-file .env --port 0 --open-browser
) else (
    where uv >nul 2>&1
    if errorlevel 1 (
        echo Installe uv pour preparer l'environnement Python du projet.
        goto :echec
    )
    uv run --locked --env-file .env python scripts\serve_studio.py --port 0 --open-browser
)
if errorlevel 1 goto :echec
popd
exit /b 0

:echec
popd
pause
exit /b 1
