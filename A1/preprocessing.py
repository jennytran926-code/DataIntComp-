import json
import re

# load reviews from file
def load_reviews(filepath):
    reviews = []
    with open(filepath, 'r') as f:
        for line in f:
            line = line.strip()
            if line:
                review = json.loads(line)
                reviews.append(review)
    return reviews

# regex setup
delim_pattern = r'[\s\d()\[\]{}.!?,;:+=\-_"\'`~#@&*%€$§\\/]+'

#tokenization
def tokenize(text):
    tokens = re.split(delim_pattern, text) # removes whitespace
    tokens = [t.lower() for t in tokens if t] # t.lower changes everything to lowercase (case folding)
    return tokens

# putting it together
def process_reviews(filepath):
    reviews = load_reviews(filepath)
    processed = []
    for review in reviews:
        tokens = tokenize(review['reviewText'])
        category = review['category']
        processed.append((category, tokens))
    return processed

# testing
processed = process_reviews('reviews_devset.json')
print(processed[0])