# Pin the base image by digest for a bit-for-bit rebuild, e.g.
#   docker buildx imagetools inspect python:3.12-slim   ->  FROM python:3.12-slim@sha256:<digest>
# The digest is deliberately not guessed here.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
COPY src ./src
COPY configs ./configs
RUN uv sync --frozen --no-dev
ENTRYPOINT ["uv", "run", "--frozen", "--no-dev", "python", "-m", "aegismm"]
CMD ["demo"]
