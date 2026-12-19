# Server deployment. Put an HTTPS reverse proxy in front before using real client data.
#   docker build -t nda-erp .
#   docker run -d -p 8000:8000 -v nda-data:/data -e NDA_SETUP_CODE=choose-a-code nda-erp
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY static ./static
ENV NDA_DATA_DIR=/data NDA_NETWORK=1
EXPOSE 8000
CMD ["python", "app.py"]
