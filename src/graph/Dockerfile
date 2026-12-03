# Build từ gốc repo: docker compose build graph
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt requirements.txt
COPY src/graph/requirements.txt src/graph/requirements.txt
RUN pip install --no-cache-dir -r src/graph/requirements.txt
COPY contract contract
COPY src/graph src/graph
COPY ontology ontology
COPY fixtures fixtures
COPY queries queries
ENTRYPOINT ["python", "-m", "src.graph"]
