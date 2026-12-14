FROM apache/airflow:3.4.1-python3.12
# dbt in its own virtualenv so its pins never fight Airflow's.
USER root
RUN python -m venv /opt/dbt && /opt/dbt/bin/pip install --no-cache-dir dbt-core==1.12.8 dbt-postgres==1.11.0 \
 && mkdir -p /opt/propdata && chown -R airflow:root /opt/propdata
USER airflow
COPY --chown=airflow:root pyproject.toml /opt/propdata/
COPY --chown=airflow:root src /opt/propdata/src
COPY --chown=airflow:root sql /opt/propdata/sql
COPY --chown=airflow:root transform /opt/propdata/transform
RUN pip install --no-cache-dir "/opt/propdata"
ENV PROPDATA_SQL_DIR=/opt/propdata/sql
COPY --chown=airflow:root dags /opt/airflow/dags
