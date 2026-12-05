FROM python:3.12.10-slim@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db AS dependencies
WORKDIR /build
COPY services/verdict/requirements.txt ./services/verdict/requirements.txt
COPY services/scouts/requirements.txt ./services/scouts/requirements.txt
COPY services/kb/requirements.txt ./services/kb/requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r services/scouts/requirements.txt -r services/kb/requirements.txt \
        PyYAML==6.0.3 psutil==7.1.3

FROM python:3.12.10-slim@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin evaluation \
    && install -d -o 10001 -g 10001 /reports
COPY --from=dependencies /install /usr/local
COPY contracts ./contracts
COPY services/source_api.py ./services/source_api.py
COPY services/kb ./services/kb
COPY services/scouts ./services/scouts
COPY services/tools ./services/tools
COPY services/trends ./services/trends
COPY services/validation_scorers ./services/validation_scorers
COPY services/scoring_model ./services/scoring_model
COPY services/verdict ./services/verdict
COPY jobs ./jobs
COPY tests ./tests
COPY config ./config
COPY rubrics ./rubrics
COPY data/m10/v1 ./data/m10/v1
COPY data/m10/base-model.json data/m10/verdict-families-v1.txt ./data/m10/
COPY data/evaluation ./data/evaluation
ENV PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
USER 10001
ENTRYPOINT ["python", "-m", "jobs.evaluation"]
CMD ["fixture", "--output", "/reports/fixture"]
