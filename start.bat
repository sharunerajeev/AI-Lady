@echo off
echo Starting AI Insurance Assistant...

if not exist .env (
    echo No .env file found. Creating from .env.example...
    copy .env.example .env
    echo Created .env. Edit it to configure Ollama or Azure OpenAI.
)

if not exist venv (
    echo Creating virtual environment...
    python -m venv venv
)

call venv\Scripts\activate.bat

echo Installing dependencies...
pip install -q --upgrade pip
pip install -q -r requirements.txt

echo.
echo AI Insurance Assistant is starting:
echo   - Web UI:   http://localhost:8000
echo   - API Docs: http://localhost:8000/docs
echo   - Health:   http://localhost:8000/api/v1/health
echo.

python main.py
