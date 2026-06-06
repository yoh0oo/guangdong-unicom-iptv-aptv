FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    IPTV_BIND_HOST=0.0.0.0 \
    IPTV_BIND_PORT=8088

WORKDIR /app

RUN addgroup --system app && adduser --system --ingroup app app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY iptv.py run.py ./
COPY iptv_source ./iptv_source

USER app
EXPOSE 8088

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import json, urllib.request; data=json.load(urllib.request.urlopen('http://127.0.0.1:8088/health', timeout=3)); raise SystemExit(0 if data.get('ok') else 1)"

CMD ["python", "-m", "iptv_source.server", "serve"]
