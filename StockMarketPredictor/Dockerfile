FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 ANONYMIZED_TELEMETRY=False
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python build_demo.py && python -c "from main import app; assert app.version == '4.1.0'; assert any(r.path == '/market/forecast' for r in app.routes); print('FinIntel 4.1.0 market endpoint verified')" && useradd -m appuser && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]
