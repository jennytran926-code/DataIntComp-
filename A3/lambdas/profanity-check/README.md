# Profanity Check Lambda

Triggered after a review goes through preprocessing and **processed** S3 bucket
is written to. Checks for profanity words and writes the result to the
**profanity-results** S3 bucket, which in turn triggers impolite review count 
Lambda.

## Pipeline
`processed data -> profanity filter -> profanity-results`

Applied to `summary_tokens` and `reviewText_tokens` fields gotten from preprocessing step.

## Files
- `handler.py`        - AWS glue: S3 trigger, SSM bucket lookup, read/write S3.
- `requirements.txt`  - Python dependency: profanityfilter, nltk.

## Configuration (SSM parameter store)
- `/dic2026-group24/tables/profanity-results` - destination bucket name.

## Output contract (consumed downstream)
```json
{
    "review_id": "<S3 object key>",
    "reviewerID": "...",
    "asin": "...",
    "overall": 5.0,
    "has_profanity": "TRUE"
}
```

## Notes
NLTK data (`wordnet`, `omw-1.4`) is downloaded into a bundled `nltk_data/`
folder at deploy time by `run.sh` and is not committed to the repo.