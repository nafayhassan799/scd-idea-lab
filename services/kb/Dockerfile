FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS dependencies
WORKDIR /build
COPY services/verdict/requirements.txt ./services/verdict/requirements.txt
COPY services/scouts/requirements.txt ./services/scouts/requirements.txt
COPY services/kb/requirements.txt ./services/kb/requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r services/scouts/requirements.txt -r services/kb/requirements.txt

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS model
WORKDIR /build
COPY services/kb/model_files.py .
RUN python model_files.py --target /model

FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391 AS runtime
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3.12 ca-certificates libstdc++6 libgomp1 \
    && ln -s /usr/bin/python3.12 /usr/local/bin/python \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONPATH=/usr/local/lib/python3.12/site-packages
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=dependencies /install /usr/local
COPY --from=model /model /model
COPY contracts ./contracts
COPY services/source_api.py ./services/source_api.py
COPY services/kb ./services/kb
COPY jobs/ingestion/__init__.py jobs/ingestion/discussion_index.py jobs/ingestion/normalize.py ./jobs/ingestion/
COPY services/tools/sources.py services/tools/discussions.py services/tools/discussion_allowlist.py ./services/tools/
ENV KB_MODEL_DIR=/model PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
USER 10001

FROM runtime AS ingestion
COPY jobs/ingestion ./jobs/ingestion
COPY services/tools/sources.py ./services/tools/sources.py
ENTRYPOINT ["python", "-m", "jobs.ingestion.run"]

FROM runtime AS kb
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=4s --start-period=10s \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/ready', timeout=3)"
CMD ["python", "-m", "uvicorn", "services.kb.main:app", "--host", "0.0.0.0", "--port", "8000"]
