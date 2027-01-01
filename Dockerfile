# syntax=docker/dockerfile:1
ARG PYTHON_VERSION=3.15

FROM python:${PYTHON_VERSION}-alpine AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv

WORKDIR /build
COPY pyproject.toml ./
COPY src ./src
RUN /opt/venv/bin/pip install . \
    && /opt/venv/bin/pip uninstall --yes pip


FROM python:${PYTHON_VERSION}-alpine

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN addgroup -S -g 10001 zeitgeister \
    && adduser -S -D -H -u 10001 -G zeitgeister zeitgeister \
    && install -d -o zeitgeister -g zeitgeister /data

COPY --from=builder /opt/venv /opt/venv
COPY docker/config.yaml /etc/zeitgeister/config.yaml

USER 10001:10001
WORKDIR /data
VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1

ENTRYPOINT ["zeitgeister", "--config", "/etc/zeitgeister/config.yaml"]
CMD ["run"]
