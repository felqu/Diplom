FROM python:3.12-slim
WORKDIR /app
COPY --from=llm_client /pyproject.toml /opt/llm-client/
COPY --from=llm_client /src /opt/llm-client/src
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir /opt/llm-client .
CMD ["uvicorn", "knowledge_ai_service.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
