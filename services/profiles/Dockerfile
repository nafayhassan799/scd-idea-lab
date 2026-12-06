FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /build
COPY services/verdict/requirements.txt ./requirements-api.txt
COPY services/profiles/requirements.txt ./requirements-profiles.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements-api.txt -r requirements-profiles.txt

FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3.12 ca-certificates \
    && ln -s /usr/bin/python3.12 /usr/local/bin/python \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONPATH=/usr/local/lib/python3.12/site-packages
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /install /usr/local
COPY contracts/*.py ./contracts/
COPY services/request_errors.py ./services/request_errors.py
COPY services/profiles ./services/profiles
USER 10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "services.profiles.main:app", "--host", "0.0.0.0", "--port", "8000"]
