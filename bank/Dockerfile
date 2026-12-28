# Recipe for the QSafe Bank app container.
# Docker Compose builds it from the repository root: docker compose up --build

# A small official Python image on Debian 13 ("trixie"), pinned to an exact version.
FROM python:3.12.16-slim-trixie

# Don't write .pyc files, print log lines straight away, and keep pip quiet.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /srv

# Packages first: Docker reuses this layer when only our own code changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Then our code.
COPY app ./app

# Run as an ordinary user, not root, so a break-in gets as little as possible.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin bank
USER bank

EXPOSE 8000

# Docker asks this every 15 seconds and marks the container healthy or unhealthy.
# It's a full HTTPS visit, like Nginx's. It fails if the certificate is wrong or expired.
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import ssl, urllib.request as web; \
        ca = ssl.create_default_context(cafile='/ca_cert'); \
        web.urlopen('https://app.localhost:8000/health', timeout=4, context=ca)"]

# The app speaks only HTTPS, also to Nginx (crypto layer 9). The key and the certificate come from compose.yaml.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--ssl-keyfile", "/run/secrets/app_tls_key", "--ssl-certfile", "/app_tls_cert"]
