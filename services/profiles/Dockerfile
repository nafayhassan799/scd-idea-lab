FROM python:3.12.10-slim AS build
WORKDIR /build
COPY services/verdict/requirements.txt ./requirements-api.txt
COPY services/profiles/requirements.txt ./requirements-profiles.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements-api.txt -r requirements-profiles.txt

FROM python:3.12.10-slim
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /install /usr/local
COPY contracts/*.py ./contracts/
COPY services/request_errors.py ./services/request_errors.py
COPY services/profiles ./services/profiles
USER 10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "services.profiles.main:app", "--host", "0.0.0.0", "--port", "8000"]
