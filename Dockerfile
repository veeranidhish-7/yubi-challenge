FROM python:3.13.0-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml requirements.lock ./
COPY src/ ./src/
COPY data/ ./data/

RUN pip install --no-cache-dir --no-deps -e .

ENTRYPOINT ["bond-engine"]
CMD ["--input", "data/sample_bond.json"]
