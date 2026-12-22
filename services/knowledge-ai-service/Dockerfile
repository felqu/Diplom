FROM python:3.12-slim
WORKDIR /app
COPY --from=knowledge_rpc /pyproject.toml /opt/knowledge-rpc/
COPY --from=knowledge_rpc /src /opt/knowledge-rpc/src
COPY --from=llm_client /pyproject.toml /opt/llm-client/
COPY --from=llm_client /src /opt/llm-client/src
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir /opt/llm-client /opt/knowledge-rpc .
CMD ["python", "-m", "knowledge_ai_service.main"]
