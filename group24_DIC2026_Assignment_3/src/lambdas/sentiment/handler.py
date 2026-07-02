"""
Sentiment-analysis Lambda.

Triggered when the preprocess Lambda writes a cleaned review into the
"processed" S3 bucket. Reads the token lists + star rating from that object,
scores the sentiment (VADER over the text, blended with the overall rating),
and writes one item per review into the sentiment DynamoDB table.

"""
import json
import os
import typing
from decimal import Decimal
from urllib.parse import unquote_plus

import boto3
import nltk

nltk.data.path.append(os.path.join(os.path.dirname(__file__), "nltk_data"))

from sentiment_analysis import classify_sentiment

if typing.TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_ssm import SSMClient
    from mypy_boto3_dynamodb import DynamoDBServiceResource

endpoint_url = None
if os.getenv("STAGE") == "local":
    endpoint_url = "http://localhost:4566"

s3: "S3Client" = boto3.client("s3", endpoint_url=endpoint_url)
ssm: "SSMClient" = boto3.client("ssm", endpoint_url=endpoint_url)
dynamodb: "DynamoDBServiceResource" = boto3.resource("dynamodb", endpoint_url=endpoint_url)


def get_sentiment_table_name() -> str:
    parameter = ssm.get_parameter(Name="/dic2026-group24/tables/sentiment")
    return parameter["Parameter"]["Value"]


def to_decimal(x):
    """DynamoDB rejects float; round-trip through str to keep it exact-ish."""
    return Decimal(str(x))


def iter_s3_records(event):
    if isinstance(event, dict):
        if event.get("Event") == "s3:TestEvent":
            return []
        if isinstance(event.get("Records"), list):
            return event["Records"]
        if "s3" in event:
            return [event]
    if isinstance(event, list):
        return event
    raise ValueError(f"unsupported S3 event payload: {event!r}")


def handler(event, context):
    table = dynamodb.Table(get_sentiment_table_name())

    for record in iter_s3_records(event):
        source_bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])
        print(f"sentiment {source_bucket}/{key}")

        obj = s3.get_object(Bucket=source_bucket, Key=key)
        review = json.loads(obj["Body"].read().decode("utf-8"))

        result = classify_sentiment(
            summary_tokens=review.get("summary_tokens", []),
            review_tokens=review.get("reviewText_tokens", []),
            overall=review.get("overall"),
        )

        item = {
            "review_id": review.get("review_id", key),
            "reviewerID": review.get("reviewerID"),
            "asin": review.get("asin"),
            "category": review.get("category"),
            "sentiment": result["sentiment"],
            "compound": to_decimal(result["compound"]),
            "text_score": to_decimal(result["text_score"]),
        }
        if result["rating_score"] is not None:
            item["rating_score"] = to_decimal(result["rating_score"])
        if review.get("overall") is not None:
            item["overall"] = to_decimal(review["overall"])

        item = {k: v for k, v in item.items() if v is not None}
        table.put_item(Item=item)

    return {"statusCode": 200}