"""
SignalWatch — PySpark aggregation pipeline.

Loads cleaned+deduped event records into a Spark DataFrame and computes
per-company aggregate metrics used for risk scoring.

IMPORTANT: This is the only module (along with spark_session.py) that
imports pyspark. All other modules should be testable without Spark.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    FloatType,
    IntegerType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

from src.spark_jobs.spark_session import get_spark_session


# Explicit schema — never rely on inferSchema for correctness-critical data
EVENT_SCHEMA = StructType([
    StructField("event_id", StringType(), nullable=True),
    StructField("company_name_normalized", StringType(), nullable=False),
    StructField("company_name_original", StringType(), nullable=True),
    StructField("category_normalized", StringType(), nullable=False),
    StructField("severity_clean", IntegerType(), nullable=False),
    StructField("confidence_clean", FloatType(), nullable=False),
    StructField("published_at_parsed", TimestampType(), nullable=False),
    StructField("country_normalized", StringType(), nullable=True),
    StructField("reporting_source", StringType(), nullable=True),
    StructField("description", StringType(), nullable=True),
    StructField("source", StringType(), nullable=True),
])


def records_to_spark_df(
    records: List[Dict[str, Any]],
    spark: Optional[SparkSession] = None,
) -> DataFrame:
    """
    Convert cleaned event records to a Spark DataFrame with explicit schema.

    Args:
        records: List of cleaned event dicts.
        spark: Optional SparkSession (creates one if not provided).

    Returns:
        Spark DataFrame with EVENT_SCHEMA.
    """
    if spark is None:
        spark = get_spark_session()

    # Extract only the fields our schema expects and coerce types
    rows = []
    for r in records:
        rows.append({
            "event_id": r.get("event_id"),
            "company_name_normalized": r.get("company_name_normalized"),
            "company_name_original": r.get("company_name_original"),
            "category_normalized": r.get("category_normalized"),
            "severity_clean": int(r["severity_clean"]),
            "confidence_clean": float(r["confidence_clean"]),
            "published_at_parsed": r.get("published_at_parsed"),
            "country_normalized": r.get("country_normalized"),
            "reporting_source": r.get("reporting_source"),
            "description": r.get("description"),
            "source": r.get("source"),
        })

    # Use pandas as intermediate to handle datetime conversion cleanly
    pdf = pd.DataFrame(rows)

    # Normalize datetimes: strip timezone info (all data is UTC) to avoid
    # mixed tz-aware/naive errors when converting to Spark TimestampType
    def _to_naive_datetime(dt):
        if dt is None:
            return pd.NaT
        if hasattr(dt, 'tzinfo') and dt.tzinfo is not None:
            return dt.replace(tzinfo=None)
        return dt

    pdf["published_at_parsed"] = pdf["published_at_parsed"].apply(_to_naive_datetime)
    pdf["published_at_parsed"] = pd.to_datetime(pdf["published_at_parsed"])
    pdf["severity_clean"] = pdf["severity_clean"].astype("int32")
    pdf["confidence_clean"] = pdf["confidence_clean"].astype("float32")

    return spark.createDataFrame(pdf, schema=EVENT_SCHEMA)


def compute_company_aggregates(df: DataFrame) -> DataFrame:
    """
    Group events by company and compute aggregate metrics.

    Metrics computed (all using native Spark functions, no Python UDFs):
        - event_count: total events
        - avg_severity: mean severity score
        - avg_confidence: mean confidence score
        - weighted_severity_sum: sum(severity * confidence)
        - last_event_date: most recent event timestamp
        - category_diversity: count of distinct categories
        - event_categories: list of distinct categories

    Args:
        df: Spark DataFrame of cleaned events (EVENT_SCHEMA).

    Returns:
        Spark DataFrame with one row per company.
    """
    return (
        df.groupBy("company_name_normalized")
        .agg(
            F.count("*").alias("event_count"),
            F.avg("severity_clean").alias("avg_severity"),
            F.avg("confidence_clean").alias("avg_confidence"),
            F.sum(
                F.col("severity_clean") * F.col("confidence_clean")
            ).alias("weighted_severity_sum"),
            F.max("published_at_parsed").alias("last_event_date"),
            F.countDistinct("category_normalized").alias("category_diversity"),
            F.collect_set("category_normalized").alias("event_categories"),
            # Keep one representative original name for display
            F.first("company_name_original").alias("company_name"),
        )
        .orderBy(F.col("event_count").desc())
    )


def aggregate_to_pandas(agg_df: DataFrame) -> pd.DataFrame:
    """
    Convert the Spark aggregated DataFrame to pandas for scoring/API use.

    Args:
        agg_df: Spark DataFrame from compute_company_aggregates().

    Returns:
        pandas DataFrame with the same columns.
    """
    pdf = agg_df.toPandas()

    # Convert event_categories from list to a stable sorted representation
    if "event_categories" in pdf.columns:
        pdf["event_categories"] = pdf["event_categories"].apply(
            lambda x: sorted(x) if isinstance(x, list) else x
        )

    return pdf


def run_spark_pipeline(
    records: List[Dict[str, Any]],
) -> pd.DataFrame:
    """
    End-to-end Spark pipeline: records → DataFrame → aggregates → pandas.

    This is the main entry point called by the pipeline runner.

    Args:
        records: List of cleaned, deduped event dicts.

    Returns:
        pandas DataFrame with per-company aggregates.
    """
    spark = get_spark_session()

    try:
        events_df = records_to_spark_df(records, spark)
        event_count = events_df.count()

        agg_df = compute_company_aggregates(events_df)
        company_count = agg_df.count()

        from src.utils.logger import get_logger
        logger = get_logger(__name__)
        logger.info(
            "Spark pipeline: %d events → %d company aggregates",
            event_count, company_count,
        )

        return aggregate_to_pandas(agg_df)

    finally:
        spark.stop()
