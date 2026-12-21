# Minimal hardened Python 3.11 runner (non-root user 65534:65534)
FROM python:3.11-alpine

RUN adduser -D -u 65534 -G nobody runner 2>/dev/null || true

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

USER 65534:65534
WORKDIR /tmp

CMD ["python3", "-I"]
