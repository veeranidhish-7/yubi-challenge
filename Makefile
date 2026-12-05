.PHONY: run test docker-build docker-run docker-test clean

IMAGE_NAME := bond-engine:0.1.0
PYTEST := .venv/bin/pytest

test:
	$(PYTEST) -v

docker-build:
	docker build -t $(IMAGE_NAME) .

docker-run:
	docker run --rm $(IMAGE_NAME) price --input data/sample_bond.json

docker-test: docker-build
	docker run --rm --entrypoint pytest $(IMAGE_NAME) -v

run: docker-build docker-run

clean:
	rm -rf .pytest_cache .hypothesis build dist *.egg-info
	find src tests -type d -name __pycache__ -exec rm -rf {} +
