# Cross-category evaluation

Compare whole-request rewrites with requirement-specific rewrites on earbuds,
robot vacuums, monitors, and backpacks. Both arms use the same request, frozen
criteria, candidate set, BM25 index, number of queries, review cap, shared
non-review evidence and response prompt. The default cap is 12 unique reviews.
Candidate selection is supplied for this diagnostic. Product discovery over
an entire catalog requires a separate end-to-end experiment.

## Data

Use [Amazon Reviews 2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023)
purchase-verified English reviews and independently curated official product
documents. Amazon listing metadata can identify candidate products and supply
listing claims. Manufacturer-confirmed facts require a manufacturer source.

| Benchmark category | Amazon source category |
| --- | --- |
| Earbuds | Electronics |
| Robot vacuums | Home_and_Kitchen |
| Monitors | Electronics |
| Backpacks | Clothing_Shoes_and_Jewelry |

Freeze the dataset revision, input checksums and parent ASIN selection before
the paired run. Check variant identity when a parent ASIN groups different
products. Keep raw reviews under ignored local paths. The extraction script
accepts an ASIN selection JSON object keyed by `earbuds`, `robot_vacuums`,
`monitors` and `backpacks`, plus the three source-category review files named
`<SourceCategory>.jsonl.gz`. It records a stable source-row identifier within
the frozen file and retains the child ASIN for review attribution.

```sh
.venv/bin/python experiments/multicategory/extract.py \
  runs/multicategory/selection.json runs/multicategory/raw \
  runs/multicategory/verified-reviews.jsonl
```

Human reviewers build the input JSON by combining extracted review objects
and curated listing/manufacturer objects under `documents`, and independently
reviewed labels under `cases`. Set `kind` to `reviewed` after review.
Document fields are `source_id`, `source_type` (`verified_review`, `listing`
or `manufacturer`), `category`, `product_id` and `text`. Record the source URL
for curated documents. Each case has `id`, `category`, `family`, `variant`,
`request`, `requirements`, `candidates`, `status` and `eligible`.
`eligible` maps a product ID to a list of alternative sufficient source-ID
bundles. Use an empty map for non-ready cases. See `smoke.json` for examples.

Include original requests, paraphrases, and changed-condition requests. Reserve
whole families for final evaluation. Before scoring, review pooled hits blind
to the search arm and retain all independently verified sufficient bundles.
A missing bundle means the runner cannot credit that evidence. Report counts
by category and status, and use scenario families as the unit for any later
inference across related prompts.

## Running

The bundled synthetic fixture runs locally with no API calls. Its response
stub uses fixture labels to exercise scoring. Its numbers are a wiring check.

```sh
PYTHONPATH=. .venv/bin/python experiments/multicategory/bench.py \
  experiments/multicategory/smoke.json runs/multicategory/smoke.jsonl --smoke
```

Use the same command with an independently reviewed dataset and `--live` for
the paired comparison. Live mode uses the existing Chat Completions adapter
and sends requests and retrieved evidence to the configured endpoint. The
runner logs the dataset SHA-256, queries, review IDs, first response and paired
outcomes by category and expected status. The first-response comparison uses
a shared evaluation prompt rather than the Sony-specific ProductDiscovery
workflow. A ready answer passes when all first-group products have an
attributed sufficient source bundle.

The repository includes the synthetic fixture. Real multi-category candidate
sets, official documents and reviewed labels still need to be curated.
