FROM python:3.12-slim AS backend
WORKDIR /app
COPY pyproject.toml .
COPY src/ src/
RUN pip install --no-cache-dir '.[web]'
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "uvicorn", "investment_analyst.web:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "src", "--access-log"]

FROM node:22-slim AS frontend
WORKDIR /app
COPY frontend/package*.json ./
RUN chown node:node /app
USER node
RUN npm ci --no-audit --no-fund
CMD ["node", "node_modules/vite/bin/vite.js", "--host", "0.0.0.0", "--port", "8000", "--strictPort"]

FROM backend AS production
COPY frontend/dist/ frontend/dist/
CMD ["python", "-m", "uvicorn", "investment_analyst.web:app", "--host", "0.0.0.0", "--port", "8000", "--access-log"]
