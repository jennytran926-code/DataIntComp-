
from pyspark.sql import SparkSession
from pyspark.ml import Pipeline
from pyspark.ml.feature import (
    RegexTokenizer, StopWordsRemover, CountVectorizer, 
    IDF, ChiSqSelector, StringIndexer
)
from pyspark.sql.functions import udf
from pyspark.sql.types import ArrayType, StringType


spark = SparkSession.builder \
    .appName("Assignment2_Part2") \
    .getOrCreate()

df = spark.read.json("hdfs:///dic_shared/amazon-reviews/full/reviews_devset.json")

# df = spark.read.json("reviews_devset.json")
df = df.select("reviewText", "category").dropna()


with open("stopwords.txt") as f:
    stopwords = [line.strip() for line in f.readlines()]

# add all single characters to stopwords
single_chars = [chr(i) for i in range(ord('a'), ord('z') + 1)]
stopwords = list(set(stopwords + single_chars))

# pipeline stages

# encode category strings as numeric labels
indexer = StringIndexer(
    inputCol="category",
    outputCol="label"
)

# tokenize
tokenizer = RegexTokenizer(
    inputCol="reviewText",
    outputCol="tokens",
    pattern=r"[ \t\d\(\)\[\]\{\}\.\!\?,;:+=\-_\"'`~#@&\*%€\$§\\/]+",
    toLowercase=True  # handles case folding
)

# remove stopwords
remover = StopWordsRemover(
    inputCol="tokens",
    outputCol="filtered",
    stopWords=stopwords
)

# TF
cv = CountVectorizer(
    inputCol="filtered",
    outputCol="tf_features"
)

# IDF
idf = IDF(
    inputCol="tf_features",
    outputCol="tfidf_features"
)

# Chi-square feature selection: top 2000 terms overall
selector = ChiSqSelector(
    numTopFeatures=2000,
    featuresCol="tfidf_features",
    outputCol="selected_features",
    labelCol="label"
)



pipeline = Pipeline(stages=[
    indexer,   
    tokenizer,  
    remover, 
    cv, 
    idf,  
    selector 
])

print("Fitting pipeline...")
model = pipeline.fit(df)
print("Pipeline fitted.")



# get vocabulary from the fitted CountVectorizer model
cv_model = model.stages[3]
vocabulary = cv_model.vocabulary

# get the indices of the selected features from the fitted ChiSqSelector
selector_model = model.stages[5]
selected_indices = selector_model.selectedFeatures

selected_terms = [vocabulary[i] for i in selected_indices]

selected_terms_sorted = sorted(selected_terms)


with open("output_ds.txt", "w") as f:
    f.write(" ".join(selected_terms_sorted))

print(f"Done. {len(selected_terms_sorted)} terms written to output_ds.txt")


spark.stop()