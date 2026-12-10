"""DAG Airflow de monitoring quotidien du modèle (ADR-0011).

Ce DAG est séparé du réentraînement : il calcule la dérive et la performance,
puis alerte. Le réentraînement reste déclenché par `retrain_model_dag.py`.
"""
from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator
except ImportError:  # Permet les tests et l'analyse statique sans installer Airflow
    DAG = None
    PythonOperator = None


def _run_monitoring_task() -> None:
    """Point d'entrée exécuté par le worker Airflow."""
    from monitoring.report import main  # pylint: disable=import-outside-toplevel

    main()


if DAG is not None and PythonOperator is not None:
    default_args = {
        "owner": "mlops",
        "depends_on_past": False,
        "retries": 1,
        "retry_delay": timedelta(minutes=5),
    }

    with DAG(
        dag_id="monitor_express_delivery_model",
        description="Dérive et performance quotidiennes du modèle (ADR-0011)",
        default_args=default_args,
        schedule="@daily",
        start_date=datetime(2026, 12, 10),
        catchup=False,
        tags=["ml", "monitoring", "tp7"],
    ) as dag:
        monitoring_task = PythonOperator(
            task_id="compute_drift_and_performance",
            python_callable=_run_monitoring_task,
        )
