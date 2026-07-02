import json 
import os
import typing
from profanityfilter import ProfanityFilter
from urllib.parse import unquote_plus
import boto3

if typing.TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_ssm import SSMClient

endpoint_url = None
if os.getenv("STAGE") == "local":
    endpoint_url = "http://localhost:4566"

s3: "S3Client" = boto3.client("s3", endpoint_url=endpoint_url)
ssm: "SSMClient" = boto3.client("ssm", endpoint_url=endpoint_url)
dynamodb  = boto3.resource("dynamodb", endpoint_url=endpoint_url)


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

pf = ProfanityFilter()

def get_table_name() -> str:
    return ssm.get_parameter(
        Name="/dic2026-group24/tables/profanity-results" 
    )["Parameter"]["Value"]

def handler(event, context):
    table = dynamodb.Table(get_table_name())

    for record in iter_s3_records(event):
        bucket = record['s3']['bucket']['name']
        key = unquote_plus(record['s3']['object']['key'])

        obj = s3.get_object(Bucket = bucket, Key=key)
        review = json.loads(obj['Body'].read().decode('utf-8'))

        summary_text = ' '.join(review['summary_tokens'])
        review_text = ' '.join(review['reviewText_tokens'])
        has_profanity = pf.is_profane(summary_text) or pf.is_profane(review_text)

        table.put_item(Item={
            "review_id":     review["review_id"],
            "reviewerID":    review["reviewerID"],
            "asin":          review["asin"],
            "overall":       str(review["overall"]),
            "has_profanity": has_profanity
        })

    return {'statusCode': 200}