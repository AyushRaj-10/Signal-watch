"""
SignalWatch — Spark session factory.

Only src/spark_jobs/* should import pyspark.
"""

from pyspark.sql import SparkSession


def get_spark_session(app_name: str = "SignalWatch") -> SparkSession:
    """
    Create or retrieve a local Spark session with sensible defaults.

    Args:
        app_name: Application name shown in Spark UI.

    Returns:
        A SparkSession configured for local execution.
    """
    spark = (
        SparkSession.builder
        .appName(app_name)
        .master("local[*]")
        .config("spark.sql.shuffle.partitions", "4")  # small dataset
        .config("spark.driver.memory", "1g")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )

    spark.sparkContext.setLogLevel("WARN")
    return spark
