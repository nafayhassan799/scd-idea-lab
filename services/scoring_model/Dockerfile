FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
WORKDIR /build
COPY services/verdict/requirements.txt ./services/verdict/requirements.txt
COPY services/scouts/requirements.txt ./services/scouts/requirements.txt
COPY services/scoring_model/requirements.txt ./services/scoring_model/requirements.txt
RUN python -m venv /opt/m10 \
    && /opt/m10/bin/pip install --no-cache-dir torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu \
    && /opt/m10/bin/pip install --no-cache-dir -r services/scouts/requirements.txt -r services/scoring_model/requirements.txt \
    && /opt/m10/bin/pip check

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /opt/m10 /opt/m10
COPY contracts ./contracts
COPY services/source_api.py ./services/source_api.py
COPY services/scoring_model ./services/scoring_model
COPY jobs/scoring_model/__init__.py jobs/scoring_model/artifacts.py jobs/scoring_model/manifest.py \
     jobs/scoring_model/prompts.py ./jobs/scoring_model/
COPY data/m10/base-model.json ./data/m10/base-model.json
COPY rubrics/m9 ./rubrics/m9
ENV PATH=/opt/m10/bin:$PATH PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 MODEL_DEVICE=cpu
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=4s --start-period=180s \
  CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=4)"
CMD ["python", "-m", "uvicorn", "services.scoring_model.main:app", "--host", "0.0.0.0", "--port", "8000", "--limit-concurrency", "24"]
