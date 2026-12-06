FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /build
ARG PYTHON_PACKAGE_INDEX=https://pypi.org/simple
COPY services/verdict/requirements.txt ./verdict/requirements.txt
COPY services/tools/requirements.txt ./tools/requirements.txt
RUN pip install --no-cache-dir --index-url "$PYTHON_PACKAGE_INDEX" --prefix=/install -r tools/requirements.txt

FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3.12 ca-certificates \
    && ln -s /usr/bin/python3.12 /usr/local/bin/python \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONPATH=/usr/local/lib/python3.12/site-packages
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && install -d -o app -g app -m 0700 /var/lib/scd-tools
COPY --from=build /install /usr/local
COPY contracts ./contracts
COPY services/source_api.py ./services/source_api.py
COPY services/tools ./services/tools
ENV PYTHONDONTWRITEBYTECODE=1 TOOLS_STATE_DB=/var/lib/scd-tools/state.sqlite3
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=3s --start-period=5s \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/ready', timeout=2)"
CMD ["python", "-m", "uvicorn", "services.tools.main:app", "--host", "0.0.0.0", "--port", "8000"]
