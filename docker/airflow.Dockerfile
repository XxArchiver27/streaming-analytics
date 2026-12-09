FROM apache/airflow:2.10.4-python3.11
COPY --chown=airflow:root pyproject.toml /opt/project/pyproject.toml
RUN pip install --no-cache-dir pandas numpy scipy statsmodels scikit-learn pyarrow pyyaml \
    clickhouse-connect requests openpyxl "dbt-core>=1.9" "dbt-clickhouse>=1.8"
