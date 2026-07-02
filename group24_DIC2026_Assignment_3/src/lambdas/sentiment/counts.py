"""
counts of reviews

   STAGE=local python lambdas/sentiment/counts.py
"""
import collections
import os

import boto3

endpoint_url = "http://localhost:4566" if os.getenv("STAGE") == "local" else None
ssm = boto3.client("ssm", endpoint_url=endpoint_url)
dynamodb = boto3.resource("dynamodb", endpoint_url=endpoint_url)

table_name = ssm.get_parameter(Name="/dic2026-group24/tables/sentiment")["Parameter"]["Value"]
table = dynamodb.Table(table_name)

counts = collections.Counter()
scan_kwargs = {
    "ProjectionExpression": "#s",
    "ExpressionAttributeNames": {"#s": "sentiment"},
}
while True:
    resp = table.scan(**scan_kwargs)
    for item in resp["Items"]:
        counts[item.get("sentiment", "unknown")] += 1
    if "LastEvaluatedKey" not in resp:
        break
    scan_kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

total = sum(counts.values())
print(f"table: {table_name}")
for sentiment in ("positive", "neutral", "negative"):
    print(f"{sentiment:>9}: {counts[sentiment]}")
print(f"{'total':>9}: {total}")