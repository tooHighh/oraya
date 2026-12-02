ARG PYTHON_IMAGE=python:3.12-slim-bookworm
FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 libstdc++6 ca-certificates gosu && rm -rf /var/lib/apt/lists/*

# Preserve separate, pinned dependency sets for the main server, OCR, and embeddings.
COPY requirements-main.deploy.txt /tmp/requirements-main.txt
RUN python -m venv /opt/main && /opt/main/bin/pip install --no-cache-dir -r /tmp/requirements-main.txt
COPY requirements-ocr.deploy.lock.txt /tmp/requirements-ocr.txt
RUN python -m venv /opt/ocr && /opt/ocr/bin/pip install --no-cache-dir -r /tmp/requirements-ocr.txt
COPY live-demo/requirements-embed.lock.txt /tmp/requirements-embed.txt
RUN python -m venv /opt/embed && /opt/embed/bin/pip install --no-cache-dir -r /tmp/requirements-embed.txt

COPY live-demo/ /app/live-demo/
COPY video_database.py /app/video_database.py
COPY migrations/ /app/migrations/
COPY ocr_engine.py benchmark_rapidocr.py /app/
COPY deploy/ /app/deploy/
COPY models/semantic/ /app/models/semantic/
COPY models/ocr/ /app/models/ocr/
COPY models/objects/ /app/models/objects/
RUN mkdir -p /app/live-demo/data/live_memory && chown -R 10001:10001 /app
ENV PATH=/opt/main/bin:$PATH \
    ORAYA_PROXY_MODE=1 \
    ORAYA_ROOM_TOKEN_FILE=/run/oraya-secrets/room_token \
    ORAYA_DB_PASSWORD_FILE=/run/oraya-secrets/db_app_password \
    ORAYA_GEMINI_API_KEY_FILE=/run/oraya-secrets/gemini_api_key \
    ORAYA_OCR_PYTHON=/opt/ocr/bin/python \
    ORAYA_OCR_MODEL_DIR=/app/models/ocr \
    ORAYA_EMBED_PYTHON=/opt/embed/bin/python \
    ORAYA_EMBED_MODEL_DIR=/app/models/semantic
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=4s --start-period=90s --retries=3 CMD ["python", "/app/deploy/healthcheck.py"]
ENTRYPOINT ["/bin/sh", "/app/deploy/entrypoint.sh"]
CMD ["python", "/app/live-demo/server.py", "--proxy-mode", "--host", "0.0.0.0", "--port", "8080", "--room-file", "/run/oraya-secrets/room_token"]
