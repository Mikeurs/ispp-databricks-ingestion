FROM gitlab-ea.beigenecorp.net:5050/dsoe_si/dataexe_containers/py-etl3.11.9:1.0.0

WORKDIR /usr/src/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config.yaml pyproject.toml secrets ./
COPY ispp_databricks_ingest ./ispp_databricks_ingest/
RUN mkdir -m 777 /tmp/azcopy
ENV AZCOPY_JOB_PLAN_LOCATION=/tmp/azcopy/jobs-plan
ENV AZCOPY_LOG_LOCATION=/tmp/azcopy/logs

ENTRYPOINT ["python", "-m", "ispp_databricks_ingest"]
