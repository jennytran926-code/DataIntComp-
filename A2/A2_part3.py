from pyspark.sql import SparkSession
from pyspark.ml import Pipeline
from pyspark.ml.feature import (
    RegexTokenizer, StopWordsRemover, CountVectorizer, 
    IDF, ChiSqSelector, StringIndexer, Normalizer
)
from pyspark.ml.classification import (
    LinearSVC, OneVsRest
)
from pyspark.ml.tuning import ParamGridBuilder

spark = SparkSession.builder.appName("Assignment2_Part3").getOrCreate()

df = spark.read.json('reviews_devset.json')
df = df.select('reviewText', 'category').dropna()

# NOTE: 60-20-20 split so we have large enough validation portion!!
train_df, val_df, test_df = df.randomSplit([0.6,0.2,0.2], seed=13)

with open('stopwords.txt') as f:
    stopwords = [line.strip() for line in f.readlines()]

single_chars = [chr(i) for i in range(ord('a'), ord('z') + 1)]
stopwords = list(set(stopwords + single_chars))

indexer = StringIndexer(
    inputCol = 'category',
    outputCol = 'label'
)

tokenizer = RegexTokenizer(
    inputCol = 'reviewText',
    outputCol= 'tokens',
    pattern = r"[ \t\d\(\)\[\]\{\}\.\!\?,;:+=\-_\"'`~#@&\*%€\$§\\/]+",
    toLowercase=True
)

remover = StopWordsRemover(
    inputCol='tokens',
    outputCol='filtered',
    stopWords=stopwords
)

cv = CountVectorizer(
    inputCol='filtered',
    outputCol='tf_features'
)

idf = IDF(
    inputCol='tf_features',
    outputCol='tfidf_features'
)

selector = ChiSqSelector(
    numTopFeatures=200,
    featuresCol='tfidf_features',
    outputCol='selected_features',
    labelCol='label'
)

normalizer = Normalizer(
    inputCol = 'selected_features',
    outputCol = 'norm_features',
    p=2.0
)

svm = LinearSVC(
    featuresCol = 'norm_features',
    labelCol= 'label',
    regParam=0.1,
    standardization=True,
    maxIter=100
)

ovr = OneVsRest(
    classifier=svm,
    featuresCol='norm_features',
    labelCol = 'label'
)

param_grid = (ParamGridBuilder()
              .addGrid(selector.numTopFeatures, [2000, 500])
              .addGrid(ovr.getClassifier().regParam, [0.01, 0.1, 1.0])
              .addGrid(ovr.getClassifier().standardization, [True, False])
              .addGrid(ovr.getClassifier().maxIter, [50, 100])
              .build()
              )


pipeline = Pipeline(stages=[
    indexer,
    tokenizer,
    remover,
    cv,
    idf,
    selector,
    normalizer,
    ovr
])

model = pipeline.fit(train_df)
predictions = model.transform(val_df)

# TODO: Modify this for next steps. Used it only to test whether the baseline runs :3
from pyspark.ml.evaluation import MulticlassClassificationEvaluator

evaluator = MulticlassClassificationEvaluator(
    labelCol='label',
    predictionCol='prediction',
    metricName='f1'
)

f1 = evaluator.evaluate(predictions)
print("Baseline F1:", f1)


