"""Daily: discover -> fetch (conditional) -> land in S3 -> load raw -> dbt build -> publish (feeds, webhooks, data version).

If neither source changed since the last successful load, the run stops after ingest (short circuit): no dbt, no publish.
"""

import datetime as dt

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, task

DEFAULT_ARGS = {"retries": 3, "retry_delay": dt.timedelta(minutes=5), "retry_exponential_backoff": True}


@dag(schedule="0 6 * * *", start_date=dt.datetime(2026, 12, 1), catchup=False, max_active_runs=1,
     default_args=DEFAULT_ARGS, tags=["propdata"], doc_md=__doc__)
def property_data():
    @task
    def discover() -> dict:
        from propdata import landing, sources
        from propdata.settings import settings

        landing.ensure_bucket()
        with sources.client() as http:
            return {"ppd": settings.ppd_url, "hpi": sources.discover_hpi_url(http)}

    @task
    def ingest_ppd(urls: dict) -> dict:
        from propdata import pipeline

        return pipeline.ingest("ppd", urls["ppd"])

    @task
    def ingest_hpi(urls: dict) -> dict:
        from propdata import pipeline

        return pipeline.ingest("hpi", urls["hpi"])

    @task.short_circuit
    def anything_new(ppd: dict, hpi: dict) -> bool:
        return any(r["status"] == "loaded" for r in (ppd, hpi))

    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command="/opt/dbt/bin/dbt build --project-dir /opt/propdata/transform --profiles-dir /opt/propdata/transform "
                     "--target-path /tmp/dbt-target --log-path /tmp/dbt-logs",
    )

    @task
    def publish(ppd: dict, hpi: dict) -> dict:
        from propdata import pipeline

        return pipeline.publish([ppd, hpi])

    urls = discover()
    ppd, hpi = ingest_ppd(urls), ingest_hpi(urls)
    anything_new(ppd, hpi) >> dbt_build >> publish(ppd, hpi)


property_data()
