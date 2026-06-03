from pyspark.sql import SparkSession
from pyspark.ml import Pipeline
from pyspark.ml.feature import (
    RegexTokenizer, StopWordsRemover, CountVectorizer, 
    IDF, ChiSqSelector, StringIndexer, Normalizer
)
from pyspark.ml.classification import (
    LinearSVC, OneVsRest
)
from pyspark.ml.tuning import ParamGridBuilder, TrainValidationSplit
from pyspark.ml.evaluation import MulticlassClassificationEvaluator

spark = SparkSession.builder.appName("Assignment2_Part3").getOrCreate()

# df = spark.read.json('reviews_devset.json')
df = spark.read.json('hdfs:///dic_shared/amazon-reviews/full/reviews_devset.json')
df = df.select('reviewText', 'category').dropna()

train_df, test_df = df.randomSplit([0.8, 0.2], seed=13)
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
              .addGrid(svm.regParam, [0.01, 0.1, 1.0])
              .addGrid(svm.standardization, [True, False])
              .addGrid(svm.maxIter, [50, 100])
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

evaluator = MulticlassClassificationEvaluator(
    labelCol='label',
    predictionCol='prediction',
    metricName='f1'
)

tvs = TrainValidationSplit(
    estimator=pipeline,
    estimatorParamMaps=param_grid,
    evaluator=evaluator,
    trainRatio=0.75,  # 75% of passed data for train, 25% for validation
    seed=13
)

# fit on train+val 
tvs_model = tvs.fit(train_df)

# evaluate best model on the test set
test_predictions = tvs_model.transform(test_df)
test_f1 = evaluator.evaluate(test_predictions)
print(f"Best model Test F1: {test_f1}")

# print all parameter combinations and their validation scores
print("\nAll parameter combinations:")
for params, score in zip(param_grid, tvs_model.validationMetrics):
    print(f"  numTopFeatures={params[selector.numTopFeatures]}, "
          f"regParam={params[svm.regParam]}, "
          f"standardization={params[svm.standardization]}, "
          f"maxIter={params[svm.maxIter]}, "
          f"F1={score:.4f}")

spark.stop()