FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home appuser
COPY app ./app
COPY static ./static
COPY datasets ./datasets
RUN mkdir -p data && python -m app.portfolio_data pretrain && chown -R appuser:appuser data
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/health',timeout=3)"
CMD ["sh","-c","export PUBLIC_ORIGIN=\"${PUBLIC_ORIGIN:-${RENDER_EXTERNAL_URL:-}}\"; exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --limit-concurrency 64 --timeout-keep-alive 5 --timeout-graceful-shutdown 30"]
