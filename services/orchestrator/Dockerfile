FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
WORKDIR /build
COPY services/verdict/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt httpx2==2.17.0 psycopg[binary]==3.3.9 psycopg-pool==3.3.3

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /install /usr/local
COPY contracts ./contracts
COPY services/source_api.py ./services/source_api.py
COPY services/kb/discussion_policy.py ./services/kb/discussion_policy.py
COPY services/tools/discussion_allowlist.py ./services/tools/discussion_allowlist.py
COPY services/orchestrator ./services/orchestrator
USER 10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "services.orchestrator.main:app", "--host", "0.0.0.0", "--port", "8000"]
