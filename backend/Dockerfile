FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN chmod +x /app/docker-entrypoint.sh \
    && addgroup --system riffmatch \
    && adduser --system --ingroup riffmatch riffmatch \
    && mkdir -p /app/uploads \
    && chown -R riffmatch:riffmatch /app

USER riffmatch
EXPOSE 5000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["gunicorn", "--worker-class", "gthread", "--threads", "100", "--workers", "1", "--timeout", "60", "--bind", "0.0.0.0:5000", "wsgi:app"]
