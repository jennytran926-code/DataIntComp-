# Preprocess Lambda

Triggered when a new review is uploaded to the **reviews** S3 bucket; 
writes the preprocessed result to the
**processed** S3 bucket, which in turn triggers the profanity-check and
sentiment-analysis Lambdas.

## Pipeline
`html unescape -> tokenize (A1 delimiter regex) -> case fold -> stopword
removal (course stopwords.txt) -> lemmatize (NLTK WordNetLemmatizer)`

Applied to both the `summary` and `reviewText` fields.

## Files
- `handler.py`        - AWS glue: S3 trigger, SSM bucket lookup, read/write S3.
- `preprocess_core.py`- Pure preprocessing logic (unit-testable, no AWS).
- `stopwords.txt`     - Course-provided stopword list (reused from A1/A2).
- `requirements.txt`  - Python dependency: nltk.

## Configuration (SSM parameter store)
- `/dic2026-group24/buckets/processed` - destination bucket name.

## Output contract (consumed downstream)
```json
{
  "review_id": "<S3 object key>",
  "reviewerID": "...",
  "asin": "...",
  "overall": 5.0,
  "category": "...",
  "summary_tokens": ["..."],
  "reviewText_tokens": ["..."]
}
```

## Notes
NLTK data (`wordnet`, `omw-1.4`) is downloaded into a bundled `nltk_data/`
folder at deploy time by `run.sh` and is not committed to the repo.