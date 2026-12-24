FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UPLOAD_DIR=/tmp/jobshield-uploads

RUN apt-get update \
    && apt-get install -y --no-install-recommends gosu tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home jobshield \
    && mkdir -p /tmp/jobshield-uploads \
    && chown jobshield:jobshield /tmp/jobshield-uploads

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt
COPY . ./
COPY docker-entrypoint.sh /usr/local/bin/jobshield-entrypoint
RUN chmod 0555 /usr/local/bin/jobshield-entrypoint

EXPOSE 10000
ENTRYPOINT ["/usr/local/bin/jobshield-entrypoint"]
