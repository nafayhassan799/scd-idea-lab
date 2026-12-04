FROM python:3.12.10-slim AS build
WORKDIR /build
COPY services/verdict/requirements.txt ./requirements.txt
COPY services/gateway/requirements.txt ./requirements-gateway.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt -r requirements-gateway.txt httpx2==2.17.0 email-validator==2.4.0

FROM python:3.12.10-slim
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /install /usr/local
COPY contracts/*.py ./contracts/
COPY services/request_errors.py ./services/request_errors.py
COPY services/gateway ./services/gateway
USER 10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "services.gateway.main:app", "--host", "0.0.0.0", "--port", "8000"]
