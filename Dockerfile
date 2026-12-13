FROM python:3.14-slim AS builder
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.13.1 && uv sync --locked --no-dev --no-install-project

FROM python:3.14-slim
ENV DATA_DIR=/data PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=builder /app/.venv .venv
COPY *.html *.py questions.json ./
COPY diplomas/ diplomas/
COPY static/ static/
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
EXPOSE 8000
VOLUME ["/data"]
CMD ["/app/.venv/bin/uvicorn","main:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
