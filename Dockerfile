FROM python:3.13.0-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml requirements.lock README.md ./
RUN pip install --no-cache-dir --no-deps -r requirements.lock

COPY src/ ./src/
COPY tests/ ./tests/
COPY data/ ./data/

RUN pip install --no-cache-dir --no-deps .

ENTRYPOINT ["bond-engine"]
CMD ["price", "--input", "data/sample_bond.json"]
