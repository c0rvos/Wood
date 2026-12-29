FROM node:22-bookworm-slim AS web
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

FROM python:3.14-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WOOD_SQLITE_PATH=/data/wood.sqlite3
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home wood && mkdir /data && chown wood /data
COPY backend ./backend
COPY --from=web /app/frontend/dist ./frontend/dist
USER wood
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=4s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3)"
CMD ["python","-m","uvicorn","backend.cloud:build","--factory","--host","0.0.0.0","--port","8080","--proxy-headers","--forwarded-allow-ips=*","--no-access-log","--ws","none"]
