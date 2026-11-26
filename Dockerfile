FROM python:3.12-slim
WORKDIR /app
ARG INSTALL_ML=false
COPY requirements.txt requirements-ml.txt ./
RUN pip install --no-cache-dir -r requirements.txt
RUN if [ "$INSTALL_ML" = "true" ]; then pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir -r requirements-ml.txt; fi
COPY *.py ./
COPY static ./static
COPY reference ./reference
RUN useradd -r -u 10001 app && mkdir -p /data && chown app /data
ENV DATA_DIR=/data HF_HOME=/data/hf PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# One worker: the model is held in memory and rate limits are per process.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
