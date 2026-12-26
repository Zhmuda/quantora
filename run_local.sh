#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export PYTHONPATH="src:.local/web-packages${PYTHONPATH:+:$PYTHONPATH}"
if ! python3 -c "from investment_analyst.web import app; import uvicorn" 2>/dev/null; then
    python3 -m pip install --target .local/web-packages --upgrade 'httpx>=0.27,<1' 'beautifulsoup4>=4.12,<5' 'fastapi>=0.115,<1' 'pydantic>=2.9,<3' 'uvicorn>=0.30,<1'
fi
exec python3 -m uvicorn investment_analyst.web:app --host 127.0.0.1 --port 8000
