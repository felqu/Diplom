FROM python:3.12-slim
WORKDIR /app
COPY --from=knowledge_rpc /pyproject.toml /opt/knowledge-rpc/
COPY --from=knowledge_rpc /src /opt/knowledge-rpc/src
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir /opt/knowledge-rpc .
CMD ["uvicorn", "api_gateway.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
