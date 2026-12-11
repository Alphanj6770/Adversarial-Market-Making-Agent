# Reproducible container. The base image is resolved to a digest at build time by `make docker-smoke`,
# which passes BASE_IMAGE=python:3.12-slim@sha256:<digest> and records it. The digest is never guessed.
ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy
RUN pip install --no-cache-dir uv==0.13.13
WORKDIR /app
COPY pyproject.toml uv.lock .python-version README.md ./
COPY src ./src
COPY configs ./configs
RUN uv sync --frozen --no-dev
ENTRYPOINT ["uv", "run", "--frozen", "--no-dev", "python", "-m", "aegismm"]
CMD ["demo"]
