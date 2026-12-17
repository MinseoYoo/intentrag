# First-response evaluation

Freeze expert labels before inference. Split development and held-out requests by family.
Give each system only the request ID, question and identical catalog/evidence snapshot.
Use independent requests without product names. Store named lookups and filter tests separately.
Use one JSON object per line. Example held-out label and prediction, respectively:

```json
{"id":"q1","family":"wind","complexity":"combined","variant":"original","status":"ready","eligible":["b"],"allowed":["a","b"],"required":{"b":[["spec1"],["review1","review2"]]}}
{"id":"q1","status":"ready","first":["a","b"],"alternatives":[],"evidence":{"b":["spec1","review2"]},"calls":2,"tokens":510}
```

Dev rows need id and family. Use variant original, paraphrase or contrast.
Allowed IDs satisfy mandatory constraints. Eligible IDs also meet the purpose.
Each required group needs one cited evidence ID for that product. Use source-qualified,
product-specific IDs. For no_match and insufficient_evidence set eligible to [] and
required to {}. Both require the correct status and empty first group.
Manually audit prose, uncertainty disclosure and whether citations entail claims.
The scorer checks structured IDs only. Purpose hit, evidence hit and violations are
reported separately. Success requires all applicable checks.

```sh
python3 experiments/public_gold/discovery.py gold.jsonl dev.jsonl direct.jsonl static.jsonl structured.jsonl dependency.jsonl adaptive.jsonl --calls 4 --tokens 8000 > comparison.json
```

First run is the baseline. Use the same model and caps, counting retries and input
plus output tokens. Caps above are examples. Supply actual run logs converted to
this schema. This evaluates external systems and ablations, it does not implement them.

## Fixed-candidate diagnostics

```sh
python3 experiments/public_gold/bench.py xpqa --data test.csv --limit 20 --output runs/check --export runs/questions.jsonl
python3 experiments/public_gold/bench.py scope --output runs/scope --export runs/scope.jsonl
```

Add --predictions answers.jsonl (rows with id and answer matching FORMAT in bench.py)
or --run-api with OPENAI_MODEL and OPENAI_API_KEY for paid direct vs planned prompts.
Use a fresh directory per experiment. Run diagnose.py --run runs/check --data test.csv
after an API run. WebShop requires its upstream Python environment and product data.
These diagnostics do not measure end-to-end discovery.
