FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir ".[api]" && useradd -r -u 10001 app
COPY sql ./sql
ENV PROPDATA_SQL_DIR=/app/sql
USER app
EXPOSE 8000
CMD ["uvicorn", "propdata.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--no-access-log"]
