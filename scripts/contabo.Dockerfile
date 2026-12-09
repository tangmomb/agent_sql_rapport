FROM python:3.12-slim-bookworm
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN pip install --no-cache-dir uv && uv sync --locked --no-dev --no-editable
ENV PATH="/app/.venv/bin:$PATH" MPLCONFIGDIR=/tmp/matplotlib HOME=/tmp
ENTRYPOINT ["report"]
