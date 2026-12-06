FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
WORKDIR /build
COPY services/verdict/requirements.txt ./verdict/requirements.txt
COPY services/tools/requirements.txt ./tools/requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r tools/requirements.txt

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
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
