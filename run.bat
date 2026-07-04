@echo off
rem Inicia el servidor web RAG Search con doble clic (Windows)
cd /d "%~dp0"

if not exist venv\Scripts\activate.bat (
    echo [ERROR] No se encontro el entorno virtual "venv".
    echo Crea uno primero con:  python -m venv venv
    pause
    exit /b 1
)

call venv\Scripts\activate.bat

rem Si las dependencias no estan instaladas (primera vez), instalarlas
python -c "import fastapi" >nul 2>&1
if errorlevel 1 (
    echo Instalando dependencias por primera vez, esto puede tardar varios minutos...
    echo (Si tienes GPU NVIDIA, cancela e instala antes torch con CUDA - ver README)
    pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Fallo la instalacion de dependencias.
        pause
        exit /b 1
    )
)

python app\main.py
pause
