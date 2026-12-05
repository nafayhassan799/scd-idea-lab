FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
WORKDIR /build
COPY services/verdict/requirements.txt ./requirements.txt
COPY requirements-redis.txt ./
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt -r requirements-redis.txt

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /install /usr/local
COPY contracts ./contracts
COPY config/verdict-rules.json ./config/verdict-rules.json
COPY services/verdict ./services/verdict
USER 10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "services.verdict.main:app", "--host", "0.0.0.0", "--port", "8000"]
