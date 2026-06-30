#!/usr/bin/env bash
set -e   # stop on first error, so a failed create-function is obvious

export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test
export AWS_DEFAULT_REGION=us-east-1
export MINISTACK_ENDPOINT=http://localhost:4566
AWS="aws --endpoint-url=${MINISTACK_ENDPOINT}"

### --- Preprocess Lambda ---

# Buckets: raw reviews in, processed tokens out
${AWS} s3 mb s3://dic2026-group24-reviews
${AWS} s3 mb s3://dic2026-group24-processed

# Register bucket names in SSM (read back by the handlers)
${AWS} ssm put-parameter --name /dic2026-group24/buckets/reviews   --type "String" --value "dic2026-group24-reviews"
${AWS} ssm put-parameter --name /dic2026-group24/buckets/processed --type "String" --value "dic2026-group24-processed"

# Build the deployment package: code + stopwords + pip deps + NLTK data
(
  cd lambdas/preprocess
  rm -rf package lambda.zip nltk_data
  mkdir package
  pip install -r requirements.txt -t package --platform manylinux2014_x86_64 --only-binary=:all:
  # Download NLTK corpora into a bundled folder (uses the nltk we just installed)
  PYTHONPATH=package python -m nltk.downloader -d nltk_data wordnet omw-1.4
  zip lambda.zip handler.py preprocess_core.py stopwords.txt
  zip -r lambda.zip nltk_data
  cd package
  zip -r ../lambda.zip *
)

${AWS} lambda create-function \
  --function-name preprocess \
  --runtime python3.11 \
  --timeout 30 \
  --zip-file fileb://lambdas/preprocess/lambda.zip \
  --handler handler.handler \
  --role arn:aws:iam::000000000000:role/lambda-role \
  --environment "{\"Variables\":{\"STAGE\":\"local\"}}"

PREPROCESS_ARN=$(${AWS} lambda get-function \
  --function-name preprocess \
  --query 'Configuration.FunctionArn' \
  --output text)

# Trigger: new object in the reviews bucket -> preprocess Lambda
${AWS} s3api put-bucket-notification-configuration \
  --bucket dic2026-group24-reviews \
  --notification-configuration "{\"LambdaFunctionConfigurations\":[{\"LambdaFunctionArn\": \"${PREPROCESS_ARN}\", \"Events\": [\"s3:ObjectCreated:*\"]}]}"

# sentiment block

${AWS} ssm put-parameter --name /dic2026-group24/tables/sentiment --type "String" --value "dic2026-group24-sentiment"

${AWS} dynamodb create-table \
  --table-name dic2026-group24-sentiment \
  --attribute-definitions AttributeName=review_id,AttributeType=S \
  --key-schema AttributeName=review_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST 
(
  cd lambdas/sentiment
  rm -rf package lambda.zip nltk_data
  mkdir package
  pip install -r requirements.txt -t package --platform manylinux2014_x86_64 --only-binary=:all:

  PYTHONPATH=package python -m nltk.downloader -d nltk_data vader_lexicon
  zip lambda.zip handler.py sentiment_analysis.py
  zip -r lambda.zip nltk_data
  cd package
  zip -r ../lambda.zip *
)

${AWS} lambda create-function \
  --function-name sentiment-analysis \
  --runtime python3.11 \
  --timeout 30 \
  --zip-file fileb://lambdas/sentiment/lambda.zip \
  --handler handler.handler \
  --role arn:aws:iam::000000000000:role/lambda-role \
  --environment "{\"Variables\":{\"STAGE\":\"local\"}}"

SENTIMENT_ARN=$(${AWS} lambda get-function \
  --function-name sentiment-analysis \
  --query 'Configuration.FunctionArn' \
  --output text)

#profanity check block

${AWS} ssm put-parameter --name /dic2026-group24/tables/profanity-results --type "String" --value "dic2026-group24-profanity-results"
${AWS} dynamodb create-table \
  --table-name dic2026-group24-profanity-results \
  --attribute-definitions AttributeName=review_id,AttributeType=S \
  --key-schema AttributeName=review_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --stream-specification StreamEnabled=true,StreamViewType=NEW_IMAGE
(
  cd lambdas/profanity-check
  rm -rf package lambda.zip
  mkdir package
  pip install -r requirements.txt -t package --platform manylinux2014_x86_64 --only-binary=:all:
  zip lambda.zip handler.py
  cd package
  zip -r ../lambda.zip *
)

${AWS} lambda create-function \
  --function-name profanity-check \
  --runtime python3.11 \
  --timeout 30 \
  --zip-file fileb://lambdas/profanity-check/lambda.zip \
  --handler handler.handler \
  --role arn:aws:iam::000000000000:role/lambda-role \
  --environment "{\"Variables\":{\"STAGE\":\"local\"}}"

PROFANITY_ARN=$(${AWS} lambda get-function \
  --function-name profanity-check \
  --query 'Configuration.FunctionArn' \
  --output text)

# Impolite-counter block

# Customers table: tracks impolite_count and banned flag per reviewer
${AWS} ssm put-parameter --name /dic2026-group24/tables/customers --type "String" --value "dic2026-group24-customers"

${AWS} dynamodb create-table \
  --table-name dic2026-group24-customers \
  --attribute-definitions AttributeName=reviewerID,AttributeType=S \
  --key-schema AttributeName=reviewerID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST

(
  cd lambdas/impolite-counter
  rm -rf lambda.zip
  zip lambda.zip handler.py
)

${AWS} lambda create-function \
  --function-name impolite-counter \
  --runtime python3.11 \
  --timeout 30 \
  --zip-file fileb://lambdas/impolite-counter/lambda.zip \
  --handler handler.handler \
  --role arn:aws:iam::000000000000:role/lambda-role \
  --environment "{\"Variables\":{\"STAGE\":\"local\"}}"

STREAM_ARN=$(${AWS} dynamodb describe-table \
  --table-name dic2026-group24-profanity-results \
  --query 'Table.LatestStreamArn' \
  --output text)

${AWS} lambda create-event-source-mapping \
  --function-name impolite-counter \
  --event-source-arn "${STREAM_ARN}" \
  --starting-position LATEST \
  --batch-size 10

if [ -z "${PROFANITY_ARN}" ] || [ -z "${SENTIMENT_ARN}" ]; then
  echo "ERROR: a lambda ARN is empty — a create-function above failed" >&2
  exit 1
fi

# notification configuration

${AWS} s3api put-bucket-notification-configuration \
  --bucket dic2026-group24-processed \
  --notification-configuration "{\"LambdaFunctionConfigurations\":[{\"LambdaFunctionArn\": \"${PROFANITY_ARN}\", \"Events\": [\"s3:ObjectCreated:*\"]},{\"LambdaFunctionArn\": \"${SENTIMENT_ARN}\", \"Events\": [\"s3:ObjectCreated:*\"]}]}"
