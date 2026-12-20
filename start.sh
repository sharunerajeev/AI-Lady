#!/bin/bash
set -e

echo "Starting AI Insurance Assistant..."

if [ ! -f .env ]; then
    echo "No .env file found. Creating from .env.example..."
    cp .env.example .env
    echo "Created .env. Edit it to configure Ollama or Azure OpenAI (defaults to fallback mode)."
fi

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate

echo "Installing dependencies..."
pip install -q --upgrade pip
pip install -q -r requirements.txt

echo ""
echo "AI Insurance Assistant is starting:"
echo "  - Web UI:   http://localhost:8000"
echo "  - API Docs: http://localhost:8000/docs"
echo "  - Health:   http://localhost:8000/api/v1/health"
echo ""

python main.py
