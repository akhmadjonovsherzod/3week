"""
UrbanCart daily sales pipeline (Week 3).

Every day at 06:00 Tashkent time, load yesterday's POS files into the warehouse, check the data
quality, publish the mart and write the daily report. Requirements: TASKS.md, T8-T10.

Tasks:   [wait_for_sales, create_tables] >> load_sales >> check_quality >> build_daily_summary >> write_report

Useful imports (Airflow 3):
    import pendulum
    from airflow.sdk import DAG, task, Variable
    from airflow.exceptions import AirflowFailException
    from airflow.providers.standard.sensors.python import PythonSensor
    from airflow.providers.postgres.hooks.postgres import PostgresHook

Your pipeline code is the `urbancart` package in include/ (it's on PYTHONPATH):
    from urbancart import files, transform, warehouse, report
"""
from __future__ import annotations

import datetime as dt

import pendulum
from airflow.sdk import DAG, Variable, task
from airflow.exceptions import AirflowFailException
from airflow.providers.standard.sensors.python import PythonSensor
from airflow.providers.postgres.hooks.postgres import PostgresHook


def get_business_date(logical_date) -> dt.date:
    local_date = logical_date.in_timezone("Asia/Tashkent").date()
    return local_date - dt.timedelta(days=1)


def get_connection():
    hook = PostgresHook(postgres_conn_id="urbancart_dw")
    return hook.get_conn()


def check_sales_ready(**context) -> bool:
    from urbancart import files

    business_date = get_business_date(context["logical_date"])
    landing_dir = Variable.get("urbancart_landing_dir", default="/opt/airflow/data/landing")
    min_share = float(Variable.get("urbancart_min_store_share", default="0.8"))
    return files.sales_ready(landing_dir, business_date, min_share)


default_args = {
    "owner": "data-team",
    "retries": 2,
    "retry_delay": dt.timedelta(minutes=5),
}

with DAG(
    dag_id="urbancart_daily",
    schedule="0 6 * * *",
    start_date=pendulum.datetime(2026, 12, 2, tz="Asia/Tashkent"),
    end_date=pendulum.datetime(2026, 12, 15, 6, tz="Asia/Tashkent"),
    catchup=True,
    max_active_runs=1,
    default_args=default_args,
    tags=["urbancart"],
) as dag:

    wait_for_sales = PythonSensor(
        task_id="wait_for_sales",
        python_callable=check_sales_ready,
        mode="reschedule",
        poke_interval=600,
        timeout=10800,
    )

    @task(task_id="create_tables")
    def create_tables_task(**context) -> None:
        from urbancart import warehouse

        conn = get_connection()
        try:
            warehouse.create_tables(conn)
        finally:
            conn.close()

    @task(task_id="load_sales")
    def load_sales_task(**context) -> dict:
        from urbancart import files, transform, warehouse

        business_date = get_business_date(context["logical_date"])
        landing_dir = Variable.get("urbancart_landing_dir", default="/opt/airflow/data/landing")

        catalog = transform.load_catalog(landing_dir)
        expected = files.expected_stores(landing_dir, business_date)
        found = files.list_sales_files(landing_dir, business_date)

        batches = {}
        for store_id, path in found.items():
            if store_id in expected:
                batches[store_id] = transform.read_sales_file(path, business_date, catalog)

        conn = get_connection()
        try:
            warehouse.load_sales(conn, business_date, batches)
        finally:
            conn.close()

        rows_loaded = 0
        for batch in batches.values():
            rows_loaded += len(batch.rows)

        return {
            "business_date": business_date.isoformat(),
            "stores": len(batches),
            "rows_loaded": rows_loaded,
        }

    @task(task_id="check_quality", retries=0)
    def check_quality_task(**context) -> None:
        from urbancart import warehouse

        business_date = get_business_date(context["logical_date"])
        max_reject_rate = float(Variable.get("urbancart_max_reject_rate", default="0.05"))

        conn = get_connection()
        try:
            problems = warehouse.check_quality(conn, business_date, max_reject_rate)
        finally:
            conn.close()

        if problems:
            raise AirflowFailException(str(problems))

    @task(task_id="build_daily_summary")
    def build_daily_summary_task(**context) -> None:
        from urbancart import warehouse

        business_date = get_business_date(context["logical_date"])

        conn = get_connection()
        try:
            warehouse.build_daily_summary(conn, business_date)
        finally:
            conn.close()

    @task(task_id="write_report")
    def write_report_task(**context) -> None:
        import json
        from pathlib import Path

        from urbancart import files, report

        business_date = get_business_date(context["logical_date"])
        landing_dir = Variable.get("urbancart_landing_dir", default="/opt/airflow/data/landing")
        reports_dir = Variable.get("urbancart_reports_dir", default="/opt/airflow/reports")

        expected = files.expected_stores(landing_dir, business_date)
        found = files.list_sales_files(landing_dir, business_date)

        conn = get_connection()
        try:
            data = report.build_report(conn, business_date, expected, found)
        finally:
            conn.close()

        report_path = Path(reports_dir) / (business_date.isoformat() + ".json")
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    t_create_tables = create_tables_task()
    t_load_sales = load_sales_task()
    t_check_quality = check_quality_task()
    t_build_daily_summary = build_daily_summary_task()
    t_write_report = write_report_task()

    [wait_for_sales, t_create_tables] >> t_load_sales >> t_check_quality >> t_build_daily_summary >> t_write_report
