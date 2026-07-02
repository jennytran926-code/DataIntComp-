import os
import typing
import boto3

if typing.TYPE_CHECKING:
    from mypy_boto3_ssm import SSMClient


endpoint_url = None
if os.getenv("STAGE") == "local":
    endpoint_url = "http://localhost:4566"

ssm: "SSMClient" = boto3.client("ssm", endpoint_url=endpoint_url)
dynamodb = boto3.resource("dynamodb", endpoint_url=endpoint_url)

BAN_THRESHOLD = 3


FLAG_FIELD = "has_profanity"
REVIEWER_KEY = "reviewerID"


def get_customers_table_name() -> str:
    return ssm.get_parameter(
        Name="/dic2026-group24/tables/customers"
    )["Parameter"]["Value"]


def handler(event, context):
    table = dynamodb.Table(get_customers_table_name())

    for record in event["Records"]:
        if record["eventName"] not in ("INSERT", "MODIFY"):
            continue

        new_image = record["dynamodb"].get("NewImage")
        if not new_image:
            continue

        if new_image.get(FLAG_FIELD, {}).get("BOOL", False) is not True:
            continue

        reviewer_id = new_image[REVIEWER_KEY]["S"]

        resp = table.update_item(
            Key={REVIEWER_KEY: reviewer_id},
            UpdateExpression="ADD impolite_count :one",
            ExpressionAttributeValues={":one": 1},
            ReturnValues="UPDATED_NEW",
        )
        count = int(resp["Attributes"]["impolite_count"])

        if count > BAN_THRESHOLD:
            try:
                table.update_item(
                    Key={REVIEWER_KEY: reviewer_id},
                    UpdateExpression="SET banned = :t",
                    ConditionExpression="attribute_not_exists(banned) OR banned = :f",
                    ExpressionAttributeValues={":t": True, ":f": False},
                )
            except dynamodb.meta.client.exceptions.ConditionalCheckFailedException:
                pass  # already banned

    return {"statusCode": 200, "processed": len(event["Records"])}