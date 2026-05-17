#!/bin/bash

# Run Chi-Square MapReduce job on the Amazon Reviews dataset
# Usage: ./run.sh <input_path> <output_file>
# Example (devset):
#   ./run.sh hdfs:///dic_shared/amazon-reviews/full/reviews_devset.json output.txt
# Example (full dataset):
#   ./run.sh hdfs:///dic_shared/amazon-reviews/full/reviewscombined.json output.txt

INPUT_PATH=${1:-hdfs:///dic_shared/amazon-reviews/full/reviewscombined.json}
OUTPUT_FILE=${2:-output.txt}

echo "Running Chi-Square MapReduce job..."
echo "Input:  $INPUT_PATH"
echo "Output: $OUTPUT_FILE"
echo ""

time python chi_square_job.py \
    -r hadoop \
    --hadoop-streaming-jar /usr/lib/hadoop/tools/lib/hadoop-streaming.jar \
    --files stopwords.txt \
    "$INPUT_PATH" \
    > "$OUTPUT_FILE"

echo ""
echo "Done! Output written to $OUTPUT_FILE"
echo "Lines in output: $(wc -l < $OUTPUT_FILE)"