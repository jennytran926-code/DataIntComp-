"""
We score sentiment with NLTK's VADER lexicon over the preprocessed tokens and
blend that text score with the review's star rating (the `overall` field), so
both the text AND the rating feed the final label.

Final label uses VADER's conventional thresholds on the (blended) score:
  >=  0.05  -> positive
  <= -0.05  -> negative
  otherwise -> neutral
"""
from nltk.sentiment.vader import SentimentIntensityAnalyzer

TEXT_WEIGHT = 0.6
RATING_WEIGHT = 0.4

POS_THRESHOLD = 0.05
NEG_THRESHOLD = -0.05

_analyzer = SentimentIntensityAnalyzer()

"""VADER compound score in [-1, 1] over a list of preprocessed tokens."""

def text_sentiment(tokens):
    if not tokens:
        return 0.0
    return _analyzer.polarity_scores(" ".join(tokens))["compound"]

"""
    Map a 1-5 star rating onto [-1, 1]:
      1 -> -1.0, 2 -> -0.5, 3 -> 0.0, 4 -> 0.5, 5 -> 1.0
    Returns None when there is no rating to fold in.
"""
def rating_sentiment(overall):
    if overall is None:
        return None
    score = (float(overall) - 3.0) / 2.0
    return max(-1.0, min(1.0, score))

"""Turn a [-1, 1] sentiment score into a positive/neutral/negative label."""

def label(score):
    if score >= POS_THRESHOLD:
        return "positive"
    if score <= NEG_THRESHOLD:
        return "negative"
    return "neutral"


"""
Score one preprocessed review.
    Returns:
      {
        "sentiment":    "positive" | "neutral" | "negative",
        "compound":     blended score in [-1, 1] (this drives the label),
        "text_score":   VADER compound over summary+reviewText tokens,
        "rating_score": star rating mapped to [-1, 1], or None if no rating,
      }
    """
def classify_sentiment(summary_tokens, review_tokens, overall=None):
    tokens = list(summary_tokens or []) + list(review_tokens or [])
    text_score = text_sentiment(tokens)
    rating_score = rating_sentiment(overall)

    if rating_score is None:
        compound = text_score
    else:
        compound = TEXT_WEIGHT * text_score + RATING_WEIGHT * rating_score

    return {
        "sentiment": label(compound),
        "compound": round(compound, 4),
        "text_score": round(text_score, 4),
        "rating_score": round(rating_score, 4) if rating_score is not None else None,
    }


if __name__ == "__main__":
    import json

    samples = [
        {"summary_tokens": ["great", "product", "love"],
         "review_tokens": ["work", "perfectly", "happy"], "overall": 5.0},
        {"summary_tokens": ["terrible"],
         "review_tokens": ["broke", "waste", "money"], "overall": 1.0},
        {"summary_tokens": ["okay"],
         "review_tokens": ["nothing", "special"], "overall": 3.0},
        {"summary_tokens": [],
         "review_tokens": ["decent", "value"], "overall": None},
    ]
    for s in samples:
        print(json.dumps({"in": s, "out": classify_sentiment(**s)}, indent=2))
        print("-" * 40)