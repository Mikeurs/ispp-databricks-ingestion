"""Orchestrate the ingestion process."""

import logging
import datetime as dt
from ispp_databricks_ingest.status import Status
from ispp_databricks_ingest.db_parq_azure import postgres_to_azure_wrapper
from ispp_databricks_ingest.db_parq_azure import oracle_to_azure_wrapper
from ispp_databricks_ingest.db_parq_azure import mssql_to_azure_wrapper
from ispp_databricks_ingest.db_parq_azure import merge_data_with_hash_sql


logger = logging.getLogger("orchestrator")

def orchestrate(config: dict, secrets: dict) -> None:
    """Orchestrate the ingestion process

    Args:
        config (dict): Config data to use for this run
        secrets (dict): Secrets/credentials
    """

    # Connect to status database
    Status.connect("ispp_databricks_ingest", secrets["status_connection_str"])
    acrhive_prefix = dt.datetime.utcnow().strftime("%Y_%m_%d_%H_%M")

    for source_name, query_list in config["queries"].items():
        queries = [x for x in query_list if x["active"]]
        if len(queries) == 0:
            continue

        print(queries[0])
        logger.info(f"Starting ingestion for {source_name} database queries")

        # Connect to source
        if source_name == "dmpp":
            # Ingest each query for this source
            for i, query in enumerate(queries, 1):
                query_status = Status(source_name)
                blob_name = query["file"].replace('.sql','').split('/')[1]
                logger.info(
                    f"Beginning ingestion on query {query['file']} "
                    f"({i} of {len(queries)} for {source_name})"
                )
                # pylint: disable=broad-exception-caught
                # Catch any exception for the given query, log it, and move to the next
                try:
                    logger.info(f"source Name: {source_name}")
                    query_status = Status(source_name)
                    az_part1 = "DefaultEndpointsProtocol=https;AccountName="
                    az_part2 = f"{query['az_stroage_acc']};AccountKey="
                    az_part3 = secrets[query['az_blob_key']]
                    az_part4 = ";EndpointSuffix=core.windows.net"
                    az_connection_string = az_part1 + az_part2 + az_part3 + az_part4
                    with open(query["file"], "r", encoding="utf8") as f:
                        sql = f.read()
                        logger.info(f"Querying and fetching all data from {source_name}")
                        # Load to blob storage as parquet
                        mssql_to_azure_wrapper(mssql_config = {
                                "host": config['dmpp']["host"],
                                "database": config['dmpp']["dbname"],
                                "user": config['dmpp']["user"],
                                "password": secrets[config['dmpp']["password"]]},
                                azure_config = {
                                "connection_string": az_connection_string,
                                "container_name": query['container'],
                                "blob_name": f"{blob_name}.parquet"},
                                sql_query = sql,
                                archive_config = {
                                "archive_container_name": query['archive_container'],
                                "archive_blob_name": f"{acrhive_prefix}_{blob_name}.parquet"})
                        merge_data_with_hash_sql(temp_view_name=query["temp_view"],
                                target_table=query["target_table"],
                                merge_key=query["merge_key"],
                                parquet_path=query['table_path'],
                                server_hostname=config['dsdi_catalog']["host"],
                                http_path=config['dsdi_catalog']["path"],
                                access_token=secrets[config['dsdi_catalog']["token"]],
                                exclude_columns=query['exclude_columns'])
                        query_status["query_count"] = 1
                        query_status.did_work()
                        query_status.write()
                except Exception as e:
                    logger.exception(e)
                    logger.warning(
                        f"Ingestion failed for query {query['file']}"
                        f" from {source_name} database"
                    )
                    query_status.error(repr(e))
                    continue

        else:
            raise ValueError("Unrecognized source database in config")
    
    # closing source connection and update
    Status.write_process_status()
    Status.close()
