# Giao diện Streamlit. Build từ gốc repo: docker compose build ui
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt requirements.txt
COPY src/graph/requirements.txt src/graph/requirements.txt
COPY src/ui/requirements.txt src/ui/requirements.txt
RUN pip install --no-cache-dir -r src/ui/requirements.txt
COPY contract contract
COPY src/graph src/graph
COPY src/ui src/ui
COPY .streamlit .streamlit
COPY ontology ontology
COPY fixtures fixtures
COPY queries queries
COPY eval/graph/silver eval/graph/silver
EXPOSE 8501
CMD ["streamlit", "run", "src/ui/app.py", "--server.address=0.0.0.0"]
