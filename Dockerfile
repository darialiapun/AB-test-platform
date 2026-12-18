# A/B-test platform: FastAPI + SQLite in one container.
#   docker build -t ab-test-platform .
#   docker run -p 8000:8000 -v ab-data:/data ab-test-platform
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AB_TEST_DB_PATH=/data/ab_test.db

WORKDIR /srv

# Dependencies first, so code changes do not reinstall them.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ app/

# Not root: the process can write only to /data, where the SQLite file lives.
RUN useradd --create-home --uid 1000 abtest && mkdir /data && chown abtest /data
USER abtest
VOLUME ["/data"]

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
