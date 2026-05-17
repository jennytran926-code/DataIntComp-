from pyspark import SparkContext
import json
import re
import heapq
import math
import os
import sys

delim_pattern = re.compile(r"[\s\d()\[\]{}.!?,;:+=\\-_\"'`~#@&*%€$§\\/]+")

def preprocess(text, stopwords):
    tokens = delim_pattern.split(text.lower())
    return set(t for t in tokens if len(t) > 1 and t not in stopwords and t.strip())

def chi_square_stat(A, B, C, D, N):
    denom = (A + B) * (A + C) * (B + D) * (C + D)
    if denom == 0:
        return 0.0
    return (N * (A * D - B * C) ** 2) / denom

def load_reviews(sc, input_path):
    if input_path.startswith("hdfs://"):
        return sc.textFile(input_path).map(json.loads)
    else:
        abs_path = os.path.abspath(input_path)
        with open(abs_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        return sc.parallelize(lines).map(json.loads)

def main(input_path, output_prefix):
    sc = SparkContext(master="local[*]", appName="ChiSquareSpark")

    stopwords = set()
    if os.path.exists("stopwords.txt"):
        with open("stopwords.txt", "r", encoding="utf-8") as f:
            stopwords = set(line.strip().lower() for line in f if line.strip())

    data = (
        load_reviews(sc, input_path)
        .filter(lambda d: d.get("category") and d.get("reviewText"))
    )

    docs = data.map(lambda d: (d["category"], preprocess(d["reviewText"], stopwords))) \
               .filter(lambda x: len(x[1]) > 0)

    N = docs.count()
    cat_doc_count = docs.mapValues(lambda _: 1).reduceByKey(lambda a, b: a + b).collectAsMap()

    term_cat_count = (
        docs.flatMap(lambda x: [((term, x[0]), 1) for term in set(x[1])])
            .reduceByKey(lambda a, b: a + b)
    )

    term_total = term_cat_count.map(lambda x: (x[0][0], x[1])).reduceByKey(lambda a, b: a + b).collectAsMap()
    term_cat = term_cat_count.collect()

    results = []
    for (term, category), A in term_cat:
        cat_total = cat_doc_count.get(category, 0)
        term_total_val = term_total.get(term, 0)
        B = term_total_val - A
        C = cat_total - A
        D = N - A - B - C
        chi = chi_square_stat(A, B, C, D, N)
        if chi > 0:
            results.append((category, (chi, term)))

    rdd_results = sc.parallelize(results)
    per_cat = (
        rdd_results.groupByKey()
        .mapValues(lambda vals: heapq.nlargest(75, vals, key=lambda x: x[0]))
        .collect()
    )

    output_file = f"{output_prefix}.txt"
    merged_terms = set()

    with open(output_file, "w", encoding="utf-8") as f:
        for category, termvals in sorted(per_cat, key=lambda x: x[0]):

            sorted_terms = sorted(termvals, key=lambda x: (-x[0], x[1]))
            parts = []

            for chi, term in sorted_terms:
                merged_terms.add(term)
                parts.append(f"{term}:{chi:.6f}")

            f.write(f"{category} {' '.join(parts)}\n")

        f.write("\n")
        merged_sorted = sorted(merged_terms)
        f.write(" ".join(merged_sorted) + "\n")

    sc.stop()

if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(1)
    main(sys.argv[1], sys.argv[2])
