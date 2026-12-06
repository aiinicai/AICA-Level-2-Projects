# FinStatement Analyzer: one image, two roles (API and UI), chosen by the compose command.
FROM python:3.12-slim

# Tesseract for scanned PDFs; DejaVu fonts so PDF reports can print the rupee sign.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FINSTAT_DATA_DIR=/data \
    PYTHONPATH=/app \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY finstat ./finstat
COPY scripts ./scripts
COPY ui ./ui
COPY pyproject.toml README.md ./

# Run as an unprivileged user; /data holds the audit trail, results and knowledge index (never uploads).
RUN useradd --create-home --uid 10001 finstat && mkdir -p /data && chown finstat /data
USER finstat
VOLUME ["/data"]

EXPOSE 8000 8501
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "finstat.app.api:app", "--host", "0.0.0.0", "--port", "8000"]
