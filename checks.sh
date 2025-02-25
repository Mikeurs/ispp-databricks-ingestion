#!/bin/bash
pylint ispp_databricks_ingest
mypy ispp_databricks_ingest
bandit ispp_databricks_ingest -r -c pyproject.toml