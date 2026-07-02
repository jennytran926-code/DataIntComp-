# Sentiment-analysis Lambda

It is triggered when the preprocess Lambda writes a cleaned review into the
**processed** S3 bucket; scores the review's sentiment and writes one item into
the **sentiment** DynamoDB table.

## Scoring
`VADER compound over (summary_tokens + reviewText_tokens)` blended with the
`overall` star rating:

```
compound = TEXT_WEIGHT * text_score + RATING_WEIGHT * rating_score
label    =  compound >=  0.05 -> positive
            compound <= -0.05 -> negative
            otherwise         -> neutral
```

Both `summary` and `reviewText` (via their token lists) **and** the `overall`
field are taken into account, as required. The rating is mapped linearly:
`1->-1.0, 2->-0.5, 3->0.0, 4->0.5, 5->1.0`.

Weights live in `sentiment_analysis.py` (`TEXT_WEIGHT = 0.6`, `RATING_WEIGHT = 0.4`).

### Why blend the rating in?
VADER is tuned for raw sentences (negation, punctuation, capitalization). Our
input is already tokenized, lowercased, stop-word filtered and lemmatized, so
some signal is lost — most importantly negations, which the course stopword
list strips. The star rating is an independent sentiment signal, so combining
the two satisfies requirement 4 *and* hedges against the lossy preprocessing.

## Files
- `handler.py`            - AWS glue: S3 trigger, SSM lookup, read S3, write DynamoDB.
- `sentiment_analysis.py` - Pure scoring logic (unit-testable, no AWS).
- `counts.py`             - Standalone helper: scans the sentiment table and prints
                            positive/neutral/negative totals for the report.
- `requirements.txt`      - Python dependency: nltk.

## Configuration (SSM parameter store)
- `/dic2026-group24/tables/sentiment` - destination DynamoDB table name.

## Input contract (consumed from the processed bucket)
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

## Output (DynamoDB item, partition key `review_id`)
```json
{
  "review_id": "<S3 object key>",
  "reviewerID": "...",
  "asin": "...",
  "category": "...",
  "sentiment": "positive | neutral | negative",
  "compound": -0.1 to 0.1,
  "text_score": -1.0 to 1.0,
  "rating_score": -1.0 to 1.0,
  "overall": 5.0
}
```

## Notes
NLTK data (`vader_lexicon`) is downloaded into a bundled `nltk_data/` folder at
deploy time by `run.sh` and is not committed to the repo.