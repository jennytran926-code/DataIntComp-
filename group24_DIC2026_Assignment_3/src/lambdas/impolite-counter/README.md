# impolite-counter

Counts impolite reviews per customer and bans repeat offenders.

## Responsibility

Implements the "counting impolite reviews / banning a user" requirement
(Assignment 3, requirement #3). A customer is **banned once they have inserted
more than 3 impolite reviews** (i.e. on their 4th).

Counting is per impolite **review**, not per bad word: one impolite review
increments the counter by exactly 1, regardless of how many bad words it
contains.

## Trigger

DynamoDB Stream on the `dic2026-group24-profanity-results` table (written by the
`profanity-check` Lambda). The table is created with
`StreamViewType=NEW_IMAGE`, and an event-source mapping connects its stream to
this function. This satisfies the "invocations triggered by DynamoDB events"
requirement.

## What it does

For each stream record:

1. Skips anything that isn't an `INSERT` / `MODIFY`.
2. Reads the new image and skips reviews where `has_profanity` is not `True`.
3. Reads `reviewerID` from the record.
4. Atomically increments `impolite_count` for that customer in the customers
   table (`ADD impolite_count :one`). The atomic update prevents lost counts
   when invocations run concurrently.
5. If the resulting count exceeds 3, sets `banned = true`. A conditional
   expression makes this idempotent, so an already-banned customer is not
   rewritten on every later impolite review.

## Field contract with profanity-check

This function depends on the schema `profanity-check` writes into the
profanity-results table:

| Field           | Type   | Used for                                  |
|-----------------|--------|-------------------------------------------|
| `has_profanity` | BOOL   | filter — only `True` rows are counted     |
| `reviewerID`    | String | partition key on the customers table      |

If `profanity-check` changes either field name, update `FLAG_FIELD` /
`REVIEWER_KEY` at the top of `handler.py`.

## Resources (created in `run.sh`)

- **Customers table** `dic2026-group24-customers`, partition key `reviewerID`
  (String). Holds `impolite_count` (Number) and `banned` (Bool).
- **SSM parameter** `/dic2026-group24/tables/customers` — the table name, read
  back by the handler (no hardcoded names, per requirement #5).
- **Stream** on `dic2026-group24-profanity-results` with view type
  `NEW_IMAGE`.
- **Event-source mapping** from that stream to this Lambda.

## Configuration

- Table name is resolved from SSM at runtime via
  `get_customers_table_name()`.
- `STAGE=local` points boto3 at MiniStack (`http://localhost:4566`), matching
  the other handlers.
- `BAN_THRESHOLD = 3` — a customer is banned when their count exceeds this.

## Dependencies

`boto3` only, which is already present in the AWS `python3.11` Lambda runtime,
so the deployment package is just `handler.py` (no `pip install` / `package/`
step needed).

## Files

- `handler.py` — the Lambda handler (logic above).
- `requirements.txt` — `boto3` (runtime-provided; listed for completeness).

## Verifying

After deploying and feeding reviews through the chain, inspect the customers
table:

```bash
aws --endpoint-url=http://localhost:4566 dynamodb scan --table-name dic2026-group24-customers
```

Expect `impolite_count` to climb per reviewer and `banned: true` to appear once
a reviewer passes 3 impolite reviews.