FROM gitlab-ea.beigenecorp.net:5050/dsoe_si/dataexe_containers/py-etl3.11.9:1.0.0

WORKDIR /usr/src/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config.yaml pyproject.toml secrets ./
COPY ispp_databricks_ingest ./ispp_databricks_ingest/
COPY queries ./queries/
COPY tmp ./tmp/
RUN chmod 777 /usr/src/app/tmp

ENTRYPOINT ["python", "-m", "ispp_databricks_ingest"]
