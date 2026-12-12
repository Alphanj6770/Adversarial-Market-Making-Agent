# Reproducible container. Base image pinned by digest (resolved with `docker buildx imagetools inspect
# python:3.12-slim` on 2026-12-12 and verified by `make docker-smoke`; linux/arm64 tested). Override with
# --build-arg BASE_IMAGE=... to move to a newer base deliberately.
ARG BASE_IMAGE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
FROM ${BASE_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy
RUN pip install --no-cache-dir uv==0.13.13
WORKDIR /app
COPY pyproject.toml uv.lock .python-version README.md ./
COPY src ./src
COPY configs ./configs
# the submitted agent and the two policies the demo compares it with; the demo checks their pinned hashes
COPY results/phase3/selected_bundle.json ./results/phase3/
COPY results/phase2/bundles/s4_joint.json results/phase2/bundles/s2_fee.json ./results/phase2/bundles/
# Editable install (the CLI locates configs/ relative to the source tree), but run the venv's Python directly
# so the container never re-syncs or rebuilds at start-up; it runs with --network none.
RUN uv sync --frozen --no-dev
ENTRYPOINT ["/app/.venv/bin/python", "-m", "aegismm"]
CMD ["demo"]
