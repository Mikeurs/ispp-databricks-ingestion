"""
This module is used to copy postgres oracle  mssql data to pandas df
to parquet and upload to Azure Blob Storage

"""
import logging
import os
import pandas as pd
import psycopg
import pyodbc
import oracledb
from azure.storage.blob import BlobServiceClient
from databricks import sql


logger = logging.getLogger("AZURE_BLOB")

def fetch_data_from_postgres(host, port, database, user, password, query):
    """
    Fetch data from PostgreSQL and return as a Pandas DataFrame.
    
    Parameters:
        host (str): PostgreSQL host.
        port (str): PostgreSQL port.
        database (str): PostgreSQL database name.
        user (str): PostgreSQL username.
        password (str): PostgreSQL password.
        query (str): SQL query to execute.
    
    Returns:
        pd.DataFrame: DataFrame containing the query results.
    """
    try:
        # Connect to PostgreSQL
        conn = psycopg.connect(
            host=host,
            port=port,
            dbname=database,
            user=user,
            password=password
        )
        # Execute query and load data into a DataFrame
        df = pd.read_sql_query(query, conn)
        return df
    except Exception as e:
        logger.warning(f"Error fetching data from PostgreSQL: {e}")
        raise
    finally:
        if conn:
            conn.close()

def write_parquet_to_azure(df, connection_string, container_name, blob_name):
    """
    Write a Pandas DataFrame as a Parquet file to Azure Blob Storage.
    
    Parameters:
        df (pd.DataFrame): DataFrame to write to Parquet.
        connection_string (str): Azure Blob Storage connection string.
        container_name (str): Azure Blob Storage container name.
        blob_name (str): Name of the blob (file) to upload.
    """
    try:
        # Save DataFrame to a local Parquet file
        local_parquet_file = "temp.parquet"
        df.to_parquet(local_parquet_file, engine="pyarrow",coerce_timestamps="us", index=False)

        #Get Source and target counts
        source_rows = df.shape[0]
        target_rows = len(pd.read_parquet(local_parquet_file))

        # Connect to Azure Blob Storage
        blob_service_client = BlobServiceClient.from_connection_string(connection_string)
        blob_client = blob_service_client.get_blob_client(container=container_name, blob=blob_name)

        if int(source_rows)==int(target_rows):
            # Upload the Parquet file to Azure Blob Storage
            with open(local_parquet_file, "rb") as data:
                blob_client.upload_blob(data, overwrite=True)

            logger.info(f"Parquet file successfully uploaded to Azure Blob Storage: {blob_name}")
        else:
            logger.info(f"Parquet file not uploaded to Azure Blob Storage: {blob_name} due to count mismatch")
            raise ValueError ("Source row counts do not match target rows")

    except Exception as e:
        logger.warning(f"Error writing Parquet file to Azure Blob Storage: {e}")
        raise
    finally:
        # Clean up the local Parquet file
        if os.path.exists(local_parquet_file):
            os.remove(local_parquet_file)

def copy_blob_to_archive(connection_string, container_name, blob_name,\
                                 archive_container_name, archive_blob_name):
    """
    Copy a blob from its current location to an archive location in Azure Blob Storage.
    
    Parameters:
        connection_string (str): Azure Blob Storage connection string.
        container_name (str): Current container name of the blob.
        blob_name (str): Current blob name.
        archive_container_name (str): Archive container name.
        archive_blob_name (str): Archive blob name.
    """
    try:
        # Connect to Azure Blob Storage
        blob_service_client = BlobServiceClient.from_connection_string(connection_string)
        # Get the source blob client
        source_blob_client = blob_service_client.get_blob_client(container=container_name,\
                                                                blob=blob_name)
        # Get the destination blob client (archive location)
        archive_blob_client = blob_service_client.get_blob_client(container=archive_container_name,\
                                                                     blob=archive_blob_name)
        if source_blob_client.exists():
            # Copy the blob to the archive location
            copy_source = source_blob_client.url
            archive_blob_client.start_copy_from_url(copy_source)
            logger.info(f"Blob successfully copied to archive location: {archive_blob_name}")
        else:
            logger.info("Blob does not exist to copy")

    except Exception as e:
        logger.warning(f"Error copying blob to archive: {e}")
        raise

def postgres_to_azure_wrapper(postgres_config, azure_config, sql_query, archive_config=None):
    """
    Wrapper function to fetch data from PostgreSQL and upload to Azure Blob Storage.
    
    Parameters:
        postgres_config (dict): Dictionary containing PostgreSQL connection details.
        azure_config (dict): Dictionary containing Azure Blob Storage details.
        sql_query (str): SQL query to execute on PostgreSQL.
    """
    try:
        # If archive_config is provided, copy the blob to the archive location
        if archive_config:
            copy_blob_to_archive(
                connection_string=azure_config["connection_string"],
                container_name=azure_config["container_name"],
                blob_name=azure_config["blob_name"],
                archive_container_name=archive_config["archive_container_name"],
                archive_blob_name=archive_config["archive_blob_name"]
            )
            logger.info("Blob successfully copied to archive location.")

        # Fetch data from PostgreSQL
        df = fetch_data_from_postgres(
            host=postgres_config["host"],
            port=postgres_config["port"],
            database=postgres_config["database"],
            user=postgres_config["user"],
            password=postgres_config["password"],
            query=sql_query
        )
        logger.info("Data fetched from PostgreSQL successfully.")

        # Write the data to Azure Blob Storage as a Parquet file
        write_parquet_to_azure(
            df=df,
            connection_string=azure_config["connection_string"],
            container_name=azure_config["container_name"],
            blob_name=azure_config["blob_name"]
        )
    except Exception as e:
        logger.warning(f"An error occurred: {e}")
        raise

def fetch_data_from_oracle(host, port, service_name, user, password, query, gva):
    """
    Fetch data from Oracle and return as a Pandas DataFrame.
    
    Parameters:
        host (str): Oracle host.
        port (str): Oracle port.
        database (str): Oracle database name.
        user (str): Oracle username.
        password (str): Oracle password.
        query (str): SQL query to execute.
    
    Returns:
        pd.DataFrame: DataFrame containing the query results.
    """
    try:
        # Initialize oracle driver
        oracledb.init_oracle_client(driver_name="Oracle")
        # Set tuning parameters
        oracledb.defaults.prefetchrows = int(
            os.getenv("oracledb.defaults.prefetchrows", default="100")
        )
        oracledb.defaults.arraysize = int(
            os.getenv("oracledb.defaults.arraysize", default="10000")
        )

        # Connect to Oracle
        conn = oracledb.connect(
            host=host,
            port=port,
            service_name=service_name,
            user=user,
            password=password,
        )
        cursor = conn.cursor()
        gva_statement = f"BEGIN APPS.INIT_GVA('{gva}'  ,'', 'NA/Dummy'); END;"
        cursor.execute(gva_statement)

        # Execute query and load data into a DataFrame
        result = cursor.execute(query)
        df = pd.DataFrame(result.fetchall(), columns=[col[0] for col in cursor.description])
        if df.shape[0] == 0:
            raise RuntimeError(
            "No data returned from oracle database")      
        return df
    except Exception as e:
        logger.warning(f"Error fetching data from Oracle: {e}")
        raise
    finally:
        conn.close()

def fetch_data_from_mssql(host, database, user, password, query):
    """
    Fetch data from MSSQL and return as a Pandas DataFrame.
    
    Parameters:
        host (str): MSSQL host.
        port (str): MSSQL port.
        database (str): MSSQL database name.
        user (str): MSSQL username.
        password (str): MSSQL password.
        query (str): SQL query to execute.
    
    Returns:
        pd.DataFrame: DataFrame containing the query results.
    """
    try:
        # Connect to MSSQL
        connection_string = f'DRIVER={{ODBC Driver 17 for SQL Server}};\
                                      SERVER={host};DATABASE={database};UID={user};PWD={password}'
        conn = pyodbc.connect(connection_string, autocommit=True)
        cursor = conn.cursor()
        # Execute query and load data into a DataFrame
        result = cursor.execute(query)
        rows = result.fetchall()
        df = pd.DataFrame.from_records(
            rows,
            columns=[col[0] for col in rows[0].cursor_description],
            coerce_float=True)
        if df.shape[0] == 0:
            raise RuntimeError(
            "No data returned from sql database" )      
        return df
    except Exception as e:
        logger.warning(f"Error fetching data from MSSQL: {e}")
        raise

    finally:
        if conn:
            conn.close()

def oracle_to_azure_wrapper(oracle_config, azure_config, sql_query, gva, archive_config=None):
    """
    Wrapper function to fetch data from PostgreSQL and upload to Azure Blob Storage.
    
    Parameters:
        oracle_config (dict): Dictionary containing Oracle connection details.
        azure_config (dict): Dictionary containing Azure Blob Storage details.
        sql_query (str): SQL query to execute on Oracle.
    """
    try:
        # If archive_config is provided, copy the blob to the archive location
        if archive_config:
            copy_blob_to_archive(
                connection_string=azure_config["connection_string"],
                container_name=azure_config["container_name"],
                blob_name=azure_config["blob_name"],
                archive_container_name=archive_config["archive_container_name"],
                archive_blob_name=archive_config["archive_blob_name"]
            )
            logger.info("Blob successfully copied to archive location.")

        # Fetch data from Oracle
        df = fetch_data_from_oracle(
            host=oracle_config["host"],
            port=oracle_config["port"],
            service_name=oracle_config["service_name"],
            user=oracle_config["user"],
            password=oracle_config["password"],
            query=sql_query,
            gva = gva
        )
        logger.info("Data fetched from Oracle successfully.")

        # Write the data to Azure Blob Storage as a Parquet file
        write_parquet_to_azure(
            df=df,
            connection_string=azure_config["connection_string"],
            container_name=azure_config["container_name"],
            blob_name=azure_config["blob_name"]
        )
    except Exception as e:
        logger.warning(f"An error occurred: {e}")
        raise

def mssql_to_azure_wrapper(mssql_config, azure_config, sql_query, archive_config=None):
    """
    Wrapper function to fetch data from MSSQL and upload to Azure Blob Storage.
    
    Parameters:
        mssql_config (dict): Dictionary containing MSSQL connection details.
        azure_config (dict): Dictionary containing Azure Blob Storage details.
        sql_query (str): SQL query to execute on PostgreSQL.
    """
    try:
        ##If archive_config is provided, copy the blob to the archive location
        if archive_config:
            copy_blob_to_archive(
                connection_string=azure_config["connection_string"],
                container_name=azure_config["container_name"],
                blob_name=azure_config["blob_name"],
                archive_container_name=archive_config["archive_container_name"],
                archive_blob_name=archive_config["archive_blob_name"]
            )
            logger.info("Blob successfully copied to archive location.")

        # Fetch data from Oracle
        df = fetch_data_from_mssql(
            host=mssql_config["host"],
            database=mssql_config["database"],
            user=mssql_config["user"],
            password=mssql_config["password"],
            query=sql_query
        )
        logger.info("Data fetched from MSSQL successfully.")

        # Write the data to Azure Blob Storage as a Parquet file
        write_parquet_to_azure(
            df=df,
            connection_string=azure_config["connection_string"],
            container_name=azure_config["container_name"],
            blob_name=azure_config["blob_name"]
        )
    except Exception as e:
        logger.warning(f"An error occurred: {e}")
        raise

def merge_data_with_hash_sql(temp_view_name, target_table, merge_key, parquet_path, server_hostname,\
                                         http_path, access_token, exclude_columns=None):
    #Create temp view with a hash column
    try:    
        connection = sql.connect(server_hostname=server_hostname,
                                http_path=http_path,
                                access_token=access_token)
        logger.info(f"Connection established for {server_hostname}")
        cursor = connection.cursor()
        # Ensure exclude_columns is a list
        if exclude_columns is None:
            exclude_columns = []

        #Load Parquet into Databricks
        load_sql = f"""
            CREATE OR REPLACE TEMPORARY VIEW {temp_view_name}
            AS
            SELECT * FROM parquet.`{parquet_path}`
        """
        cursor.execute(load_sql)
        logger.info(f"Temp view {temp_view_name} is created successfully")
        
        # Generate hash column excluding specified columns
        all_columns_sql = f"DESCRIBE {temp_view_name}"
        columns_info = cursor.execute(all_columns_sql)
        columns = [column[0] for column in columns_info.fetchall()]
        included_columns = [col for col in columns if col not in exclude_columns]
        hash_expr = "SHA2(CONCAT_WS(',', " + ", ".join([f"COALESCE(CAST({col} AS STRING), '')" for col in included_columns]) + "), 256)"
        #Create temporary view with the hash column
        hash_sql = f"""
            CREATE OR REPLACE TEMPORARY VIEW {temp_view_name}_with_hash AS 
            SELECT *, 
                {hash_expr} AS hash_key 
            FROM {temp_view_name}
        """
        cursor.execute(hash_sql)
        logger.info(f"Temp view with hash {temp_view_name}_with_hash is created successfully")
        if merge_key is None:
            #Truncate and load the table
            truncate_statement = f"TRUNCATE TABLE {target_table}"
            cursor.execute(truncate_statement)
            logger.info(f"Target table {target_table} truncated")
            insert_statement = f"INSERT INTO {target_table} SELECT * FROM {temp_view_name}_with_hash"
            cursor.execute(insert_statement)
            logger.info(f"Data inserted into table {target_table}")
        else:
            #Merge the temp view data into table
            merge_sql = f"""
                MERGE INTO {target_table} AS target
                USING {temp_view_name}_with_hash AS source
                ON target.{merge_key} = source.{merge_key}
                WHEN MATCHED AND target.hash_key <> source.hash_key THEN
                    UPDATE SET *
                WHEN NOT MATCHED THEN
                    INSERT *
                WHEN NOT MATCHED BY SOURCE THEN
                    DELETE
            """
            cursor.execute(merge_sql)
            logger.info(f"Merge operation completed successfully for {target_table}")

        #Close the connection
        if connection:
            connection.close()
            logger.info("Connection successfully closed")
    except Exception as e:
        logger.warning(f"An error occurred in merge_data_with_hash_sql function: {e}")
        raise
