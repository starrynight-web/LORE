FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY deploy/connect-cloud/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY connect_cloud /app/connect_cloud

RUN useradd -m -u 10001 loreconnect && \
    mkdir -p /var/lib/lore-connect && \
    chown -R loreconnect:loreconnect /app /var/lib/lore-connect

USER loreconnect

ENV LORE_CONNECT_CLOUD_HOST=0.0.0.0 \
    LORE_CONNECT_CLOUD_PORT=8443 \
    LORE_CONNECT_DATA_DIR=/var/lib/lore-connect

EXPOSE 8443

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8443/healthz', timeout=2).read()"

CMD ["python", "-m", "connect_cloud", "--host", "0.0.0.0", "--port", "8443"]
