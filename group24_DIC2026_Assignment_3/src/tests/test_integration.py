"""
Verifies the whole pipeline against a running MiniStack:
  upload review -> preprocess -> processed bucket
                -> profanity-check  -> profanity-results table
                -> sentiment        -> sentiment table
                -> impolite-counter -> customers table (count + ban)

Run AFTER deploying everything with run.sh, from the A3 directory:
    STAGE=local python -m pytest tests/test_integration.py -v

Follows the tutorial's tests/test_integration.py style: boto3 clients pointed
at the local MiniStack endpoint, and get_waiter() to wait for each async hop.
"""
import json
import os
import time
import typing
import uuid

import boto3
import pytest

if typing.TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_ssm import SSMClient
    from mypy_boto3_dynamodb import DynamoDBServiceResource
    from mypy_boto3_lambda import LambdaClient

# MiniStack uses dummy creds; set them so boto3 doesn't complain.
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")

ENDPOINT = "http://localhost:4566"

s3: "S3Client" = boto3.client("s3", endpoint_url=ENDPOINT)
ssm: "SSMClient" = boto3.client("ssm", endpoint_url=ENDPOINT)
dynamodb: "DynamoDBServiceResource" = boto3.resource("dynamodb", endpoint_url=ENDPOINT)
awslambda: "LambdaClient" = boto3.client("lambda", endpoint_url=ENDPOINT)


# helpers

def ssm_value(name):
    """Read a parameter value from SSM (the names everyone agreed on)."""
    return ssm.get_parameter(Name=name)["Parameter"]["Value"]


def put_review(bucket, review):
    """Upload one review as a JSON object; the S3 key becomes its review_id."""
    key = f"test-{uuid.uuid4()}.json"
    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(review).encode("utf-8"),
        ContentType="application/json",
    )
    return key


def wait_for_s3_object(bucket, key, timeout=60):
    """Wait until an object shows up in a bucket (preprocess output)."""
    s3.get_waiter("object_exists").wait(
        Bucket=bucket, Key=key,
        WaiterConfig={"Delay": 2, "MaxAttempts": timeout // 2},
    )


def wait_for_item(table, key_dict, timeout=60):
    """Poll a DynamoDB table until an item with the given key appears."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = table.get_item(Key=key_dict)
        if "Item" in resp:
            return resp["Item"]
        time.sleep(2)
    raise AssertionError(f"item {key_dict} never appeared in {table.name}")


def wait_for_condition(fn, timeout=90):
    """Poll until fn() returns a truthy value, else fail."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(2)
    raise AssertionError("condition not met within timeout")


# fixtures: resource names + lambda readiness

@pytest.fixture(scope="module")
def names():
    return {
        "reviews_bucket": ssm_value("/dic2026-group24/buckets/reviews"),
        "processed_bucket": ssm_value("/dic2026-group24/buckets/processed"),
        "profanity_table": ssm_value("/dic2026-group24/tables/profanity-results"),
        "sentiment_table": ssm_value("/dic2026-group24/tables/sentiment"),
        "customers_table": ssm_value("/dic2026-group24/tables/customers"),
    }


@pytest.fixture(autouse=True, scope="module")
def _wait_for_lambdas():
    """Make sure all four lambdas are deployed before any test runs."""
    for fn in ("preprocess", "profanity-check", "sentiment-analysis", "impolite-counter"):
        awslambda.get_waiter("function_active").wait(FunctionName=fn)


# the reviews we feed in

# A clean, clearly-positive review (no profanity, 5 stars).
CLEAN_POSITIVE = {
    "reviewerID": "TEST_CLEAN_USER",
    "asin": "TEST0001",
    "summary": "Delish",
    "reviewText": "We love the food, simple easy and fun to make.",
    "overall": 5.0,
    "category": "Patio_Lawn_and_Garden",
}

# A profane, clearly-negative review (1 star). reviewerID is set per-test.
def profane_review(reviewer_id, asin):
    return {
        "reviewerID": reviewer_id,
        "asin": asin,
        "summary": "Terrible",
        "reviewText": "This is shit, awful garbage, I hate it.",
        "overall": 1.0,
        "category": "Patio_Lawn_and_Garden",
    }


# tests 

def test_preprocess_produces_tokens(names):
    """A1+A3 preprocessing: uploaded review -> processed object with token lists."""
    key = put_review(names["reviews_bucket"], CLEAN_POSITIVE)
    wait_for_s3_object(names["processed_bucket"], key)

    obj = s3.get_object(Bucket=names["processed_bucket"], Key=key)
    processed = json.loads(obj["Body"].read().decode("utf-8"))

    assert processed["review_id"] == key
    assert processed["reviewerID"] == "TEST_CLEAN_USER"
    assert isinstance(processed["summary_tokens"], list)
    assert isinstance(processed["reviewText_tokens"], list)
    # lemmatization/stopword removal ran: tokens are lowercase, "love" survives
    assert "love" in processed["reviewText_tokens"]


def test_profanity_flag(names):
    """Profanity check: clean review flagged False, profane review flagged True."""
    profanity = dynamodb.Table(names["profanity_table"])

    clean_key = put_review(names["reviews_bucket"], CLEAN_POSITIVE)
    item = wait_for_item(profanity, {"review_id": clean_key})
    assert item["has_profanity"] is False

    dirty_key = put_review(names["reviews_bucket"],
                           profane_review("TEST_PROFANE_USER", "TEST0002"))
    item = wait_for_item(profanity, {"review_id": dirty_key})
    assert item["has_profanity"] is True


def test_sentiment_label(names):
    """Sentiment: positive review -> 'positive', profane/negative -> 'negative'."""
    sentiment = dynamodb.Table(names["sentiment_table"])

    pos_key = put_review(names["reviews_bucket"], CLEAN_POSITIVE)
    item = wait_for_item(sentiment, {"review_id": pos_key})
    assert item["sentiment"] == "positive"

    neg_key = put_review(names["reviews_bucket"],
                         profane_review("TEST_NEG_USER", "TEST0003"))
    item = wait_for_item(sentiment, {"review_id": neg_key})
    assert item["sentiment"] == "negative"


def test_counting_and_ban(names):
    """
    Counting impolite reviews + banning: one user posts 4 profane reviews,
    must end up with impolite_count >= 4 and banned == True.
    (Ban threshold is > 3, so the 4th crosses it.)
    """
    customers = dynamodb.Table(names["customers_table"])
    reviewer = "TEST_BAN_USER"

    for i in range(4):
        put_review(names["reviews_bucket"],
                   profane_review(reviewer, f"TESTBAN{i}"))
        # small gap so the stream processes each insert in order
        time.sleep(3)

    # wait until the counter has tallied all 4 and the ban flag is set
    item = wait_for_condition(
        lambda: (
            customers.get_item(Key={"reviewerID": reviewer}).get("Item")
            if customers.get_item(Key={"reviewerID": reviewer}).get("Item", {}).get("banned")
            else None
        )
    )
    assert int(item["impolite_count"]) >= 4
    assert item["banned"] is True