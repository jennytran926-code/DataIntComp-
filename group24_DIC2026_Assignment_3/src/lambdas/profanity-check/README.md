# Profanity Check Lambda

Triggered when the preprocess Lambda writes a cleaned review into the
**processed** S3 bucket. Checks the tokens for profanity and writes the result
to the **profanity-results** DynamoDB table. That write emits a DynamoDB stream
event, which in turn triggers the impolite-counter Lambda.

## Pipeline
`processed review -> profanity filter -> profanity-results table`

The check runs over the `summary_tokens` and `reviewText_tokens` produced by the
preprocessing step.

## Files
- `handler.py`        - AWS glue: S3 trigger, SSM table lookup, read S3, write DynamoDB.
- `requirements.txt`  - Python dependency: profanityfilter.

## Configuration (SSM parameter store)
- `/dic2026-group24/tables/profanity-results` - destination DynamoDB table name.

## Input (consumed from the processed bucket)
```json
{
  "review_id": "<S3 object key>",
  "reviewerID": "...",
  "asin": "...",
  "overall": 5.0,
  "summary_tokens": ["..."],
  "reviewText_tokens": ["..."]
}
```

## Output (DynamoDB item, partition key `review_id`)
```json
{
  "review_id": "<S3 object key>",
  "reviewerID": "...",
  "asin": "...",
  "overall": "5.0",
  "has_profanity": true
}
```

`has_profanity` is a boolean; `overall` is stored as a string.