"""
Pure logic only -- no AWS/Lambda code -- so it can be unit-tested locally and
imported by the Lambda handler.

Pipeline: tokenization -> case folding ->
stopword removal -> lemmatization. Applied to both the `summary` and
`reviewText` fields of each review.

Design notes:
  - Lemmatization uses NLTK's WordNetLemmatizer. Default POS is noun, which is the standard simple approach.
"""
import html
import json
import re
from nltk.stem import WordNetLemmatizer

delim_pattern = r'[\s\d()\[\]{}.!?,;:+=\-_"\'`~#@&*%€$§\\/]+'
_lemmatizer = WordNetLemmatizer()


def load_stopwords(path):
    """Read stopwords.txt (one lowercase word per line) into a set for O(1) lookup."""
    with open(path, "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def preprocess_text(text, stopwords):
    """
    Run the full pipeline on a single text field and return a list of tokens.

    Steps: unescape HTML entities -> tokenize on delimiters -> lowercase ->
    drop stopwords -> lemmatize.
    """
    if not text:
        return []
    # Raw data contains HTML entities, turn them back into characters.
    text = html.unescape(text)
    #split on delimiters, case folding, drop empties.
    tokens = re.split(delim_pattern, text)
    tokens = [t.lower() for t in tokens if t]
    tokens = [t for t in tokens if t not in stopwords]   # stopword removal
    tokens = [_lemmatizer.lemmatize(t) for t in tokens]  # lemmatization
    return tokens


def preprocess_review(review, stopwords):
    """
    Take one raw review dict and return the processed object.

    This returned dict is the CONTRACT consumed by the downstream Lambdas
    (profanity check, sentiment analysis). Keep these keys stable:
      reviewerID         -> needed by the impolite-counter to group per user
      summary_tokens     -> profanity check + sentiment
      reviewText_tokens  -> profanity check + sentiment
      overall            -> sentiment can use the star rating
      asin, category     -> carried through for reference
    (review_id is added by the handler from the S3 object key.)
    """
    return {
        "reviewerID": review.get("reviewerID"),
        "asin": review.get("asin"),
        "overall": review.get("overall"),
        "category": review.get("category"),
        "summary_tokens": preprocess_text(review.get("summary", ""), stopwords),
        "reviewText_tokens": preprocess_text(review.get("reviewText", ""), stopwords),
    }


# Local test harness
if __name__ == "__main__":
    stopwords = load_stopwords("stopwords.txt")
    with open("reviews_sample.json", "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            processed = preprocess_review(json.loads(line), stopwords)
            print(json.dumps(processed, indent=2, ensure_ascii=False))
            print("-" * 40)