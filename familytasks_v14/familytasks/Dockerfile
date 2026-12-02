FROM python:3.12-slim
ENV TZ=Asia/Kolkata PYTHONUNBUFFERED=1 \
    FAMILYTASKS_DB=/data/familytasks.db FAMILYTASKS_BACKUP_DIR=/data/backups
RUN apt-get update && apt-get install -y --no-install-recommends tzdata fonts-dejavu-core fonts-noto-core && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
VOLUME /data
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
