FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY registry ./registry
COPY src ./src
RUN python -m pip install --no-cache-dir .

RUN useradd --create-home --uid 10001 fbb \
    && mkdir -p /work \
    && chown -R fbb:fbb /work
WORKDIR /work
USER fbb
ENTRYPOINT ["fbb"]
CMD ["--help"]
