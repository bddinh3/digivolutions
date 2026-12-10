FROM python:3.12-slim
WORKDIR /project
COPY requirements-app.txt .
RUN pip install --no-cache-dir -r requirements-app.txt
COPY app ./app
COPY cypher ./cypher
# Load the CSVs into Neo4j if the database is empty, then start the web UI.
CMD ["sh", "-c", "python -m app.load_data && python -m app.main"]
