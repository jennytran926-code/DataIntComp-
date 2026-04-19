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
#reviews = load_reviews('reviews_devset.json')
#print(reviews[0]) # to test it works

# regex setup
delim_pattern = r'[\s\d()\[\]{}.!?,;:+=\-_"\'`~#@&*%€$§\\/]+'

# testing regex
#test = "Hello, world! This is a test-string with digits123 and (brackets)."
#tokens = re.split(delim_pattern, test)
#print(tokens)
# should give ['Hello', 'world', 'This', 'is', 'a', 'test', 'string', 'with', 'digits', 'and', 'brackets', '']

# filter empty strings & standardize to lowercase
def tokenize(text):
    tokens = re.split(delim_pattern, text)
    tokens = [t.lower() for t in tokens if t]
    return tokens
# testing
#reviews = load_reviews('reviews_devset.json')
#print(tokenize(reviews[0]['reviewText'])) 

# putting it together
def process_reviews(filepath):
    reviews = load_reviews(filepath)
    processed = []
    for review in reviews:
        tokens = tokenize(review['reviewText'])
        category = review['category']
        processed.append((category, tokens))
    return processed

processed = process_reviews('reviews_devset.json')
print(processed[0])