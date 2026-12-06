FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /build
COPY services/verdict/requirements.txt ./verdict/requirements.txt
COPY services/scouts/requirements.txt ./scouts/requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r scouts/requirements.txt

FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade \
    libssl3t64 openssl openssl-provider-legacy libzstd1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /install /usr/local
COPY contracts ./contracts
COPY services/source_api.py ./services/source_api.py
COPY services/scouts ./services/scouts
ENV PYTHONDONTWRITEBYTECODE=1 SCOUTS_TOOLS_URL=http://tools:8000
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=4s --start-period=5s \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/ready', timeout=3)"
CMD ["python", "-m", "uvicorn", "services.scouts.main:app", "--host", "0.0.0.0", "--port", "8000"]
