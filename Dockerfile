FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH" \
    SESNOT_MODELS=/models SESNOT_DATA=/data
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-install-project --no-dev
COPY src ./src
RUN uv sync --locked --no-dev
RUN useradd --uid 10001 app && mkdir -p /models /data && chown app /models /data
USER app
VOLUME ["/models", "/data"]
EXPOSE 8000
CMD ["uvicorn", "sesnot.api:main", "--factory", "--host", "0.0.0.0", "--port", "8000"]
