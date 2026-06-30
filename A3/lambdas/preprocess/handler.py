"""
When someone drops a new review into the "reviews" S3 bucket, this runs, cleans
the text, and saves the result into the "processed" bucket under the same file
name. That save is what kicks off the profanity and sentiment Lambdas next.

Set up the same way as the tutorial's resize Lambda:
  - STAGE=local points boto3 at MiniStack (http://localhost:4566)
  - bucket names come from SSM, not hardcoded
  - iter_s3_records() copes with the odd test event MiniStack sends
"""
import json
import os
import typing
from urllib.parse import unquote_plus

import boto3

# wordnet/omw and stopwords.txt ride along inside the zip, next to this file.
# Tell NLTK where to find them before we import our own code.
import nltk
nltk.data.path.append(os.path.join(os.path.dirname(__file__), "nltk_data"))

from preprocess_core import load_stopwords, preprocess_review

if typing.TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_ssm import SSMClient

endpoint_url = None
if os.getenv("STAGE") == "local":
    endpoint_url = "http://localhost:4566"

s3: "S3Client" = boto3.client("s3", endpoint_url=endpoint_url)
ssm: "SSMClient" = boto3.client("ssm", endpoint_url=endpoint_url)

STOPWORDS = load_stopwords(os.path.join(os.path.dirname(__file__), "stopwords.txt"))


def get_processed_bucket_name() -> str:
    parameter = ssm.get_parameter(Name="/dic2026-group24/buckets/processed")
    return parameter["Parameter"]["Value"]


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
    target_bucket = get_processed_bucket_name()

    for record in iter_s3_records(event):
        source_bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])
        print(f"preprocessing {source_bucket}/{key}")

        #grab the raw review and parse it.
        obj = s3.get_object(Bucket=source_bucket, Key=key)
        body = obj["Body"].read().decode("utf-8")
        reviews = [json.loads(line) for line in body.strip().splitlines() if line.strip()]

        #clean it up and remember which file it came from.
        processed = preprocess_review(review, STOPWORDS)
        processed["review_id"] = key

        #save it under the same name, this triggers the next Lambdas.
        s3.put_object(
            Bucket=target_bucket,
            Key=key,
            Body=json.dumps(processed).encode("utf-8"),
            ContentType="application/json",
        )

    return {"statusCode": 200}