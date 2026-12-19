# Review-grounded retrieval pilot · phases 1–10

정리된 로컬 저장소에는 동결된 평가셋과 실험 결과가 남아 있습니다. Phase 10은 동결 입력으로 재실행할 수 있습니다. 아래 데이터 구축 단계는 외부 원본을 다시 확보해야 실행할 수 있습니다.

**연구 종료** — [Phase 10 최종 보고서](FINAL.md). 적응형 재정렬이 동일 예산의 무작위 선택보다 낫다는 근거를 얻지 못했다.

Run from the intentrag root with Python 3.11 in .venv and uv. Use the existing
Amazon Reviews 2023 Electronics meta.jsonl and reviews.jsonl in
runs/local-archive/intentrag_legacy/runs/raw. Input hashes are in the generated
manifest. Full raw scan occurs on first prepare. Remove neither the raw data
nor the working caches when resuming.

```bash
./experiments/review_query/run.sh all
```

Individual commands are prepare, generate, validate, audit and evaluate.
generate sends selected public review text to the configured workspace LLM API
using gpt-5.4-mini (MAX_CALLS defaults to 250 per invocation plus up to 50 for
duplicate repair). audit uses gpt-5.4-nano for ten families with up to 20 calls.
Both can incur charges. Credentials use the existing workspace .env.
The evaluation uses pinned Hugging Face model revisions locally after download.
Use HF_HUB_OFFLINE=1 UV_OFFLINE=1 with evaluate to replay offline once cached.
Keep the current pilot directory intact for replication. Generation is stochastic.
The frozen hashes in pilot-lock.json identify this run, not a promise of identical regeneration.

## Sampling

From five Electronics groups select popular parent ASINs with enough verified reviews.
Normalize and deduplicate globally. For each product use 40 older reviews drawn
from its earliest 80% and two later reviews rated at least four stars with
first-person use cues. Exclude some overt complaints. This screens, but cannot
guarantee, purchase satisfaction. Per-product chronology is not a global cutoff.
Listing information is not time-versioned. Variant ASINs share parent targets.
Sample 20 products per group, assign 12/4/4 to train/validation/test, keep all
products searchable. Five English queries share each source review. Source text
and evidence are never search inputs. Validation checks target IDs, dates,
source IDs, normalized duplicates, 4-gram overlap coefficient >=0.8 between
source and retrieval reviews, six-word copying and heuristic brand/model filters.
The independent sample review is diagnostic only.

## Pilot scores

Each query searches 100 listings plus 4,000 review documents. Only the first
document for each parent counts. Hybrid uses product reciprocal rank fusion
(k=60). MS MARCO CrossEncoder reranks the hybrid top ten with one best dense
passage per product, truncated at 128 tokens. Unretrieved BM25 targets score zero.
Test has 200 queries, 40 reviews and 20 parent products. Bootstrap intervals
resample products with replacement, 5,000 replicates. No causal claims.

| Test | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---:|---:|---:|---:|---:|
| BM25 | .100 | .230 | .335 | .550 | .2281 |
| Dense | .080 | .280 | .370 | .595 | .2400 |
| Hybrid | .080 | .270 | .395 | .685 | .2433 |
| Hybrid + CrossEncoder | .110 | .255 | .400 | .685 | .2627 |

The target is the source parent, not an observed search query, the only
satisfactory product or evidence of incremental purchases. Generation from
popular positive reviews biases the benchmark. Do not tune on test scores.
All artifacts are under runs/review-query/pilot. scores.json contains per-split,
category and type metrics. rankings.jsonl stores top ten and target ranks.
diagnostics.json includes Hit@3 sensitivity excluding the flagged audit query.

## Phase 5 · intent retrieval

Run from the repository root after the Phase 4 files and pilot-lock.json exist.
Keep the original lock. The phase5 command may call GPT-5.4-mini up to MAX_CALLS
(default 130) on a cold cache. The offline replay assumes all model and plan caches
and the original endpoint configuration are available.

```bash
./experiments/review_query/run.sh phase5
MAX_CALLS=0 HF_HUB_OFFLINE=1 UV_OFFLINE=1 ./experiments/review_query/run.sh phase5
./experiments/review_query/run.sh compare
```

All new outputs live under runs/review-query/pilot/phase5. Ten input strings
per batch, distinct target products within each batch, no mixing of splits.
The model sees only numbered strings. A shared prompt generates all variants.
This reduces cost but can couple variants, and the same model generated the
synthetic queries. Token and time logs are cumulative across calls, not
standalone per-arm deployment costs. No online latency claim is intended.

E uses one literal rewrite. F uses one intent-expanded query. G uses two facets
and product reciprocal rank fusion. H starts from G. For the first five products
it collects the best dense document per facet. For each facet it averages the
best similarity per product across the five; it appends the lower scoring facet
to the original query and fuses that additional hybrid ranking with G.
This is a similarity proxy for evidence coverage. H has three hybrid lookups
against G's two and E/F's one. No pass/fail judgment or source review is used.

| Test (n=200) | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---:|---:|---:|---:|---:|
| E rewrite | .060 | .270 | .405 | .675 | .2374 |
| F expansion | .085 | .270 | .405 | .635 | .2495 |
| G decomposition | .130 | .295 | .460 | .660 | .2888 |
| H iterative | .105 | .290 | .475 | .705 | .2754 |

scores.json contains per-split and subgroup results and paired Hit@3 deltas.
Intervals use 5,000 product bootstrap replicates within categories. Twenty test
products and repeated inspection of this test set limit inference. The observed
G minus Dense difference is +1.5 percentage points (95% interval -6 to +8.5).
Use a fresh sample for confirmation. Compare only within this frozen catalog.

## Phase 6 · offline oracle

Run `./experiments/review_query/run.sh oracle`. Output in
`runs/review-query/pilot/phase6/` includes oracle.json, split-specific JSONL
labels and failure lists. Never use the review-derived IDs as features. Feed
only query text to a router. Use train only for fitting. success contains all
Hit@3 winners. target uses the fixed A through H priority to prefer local
strategies, with deterministic tie breaks. This is a proxy, not measured cost.
Unresolved is diagnostic and is not a no-match label. Oracle MRR uses the
best positive rank for each request, independently of that priority.
train_selected chooses a subset of each size by exhaustive training-set
coverage. Its validation and test scores still assume perfect routing.

Pilot test Hit@3 ceilings are 51.5% for local strategies and 62% overall.
Among 76 misses, 56 have a best rank of 4 through 10. Rank bands cannot
establish whether another product better fits the underlying need.

## Phase 7 · query-only routing

Run `./experiments/review_query/run.sh router` with the local Phase 5 uv and
MiniLM caches. Then use `./experiments/review_query/run.sh router --query "travel backpack with laptop storage"`
to predict a strategy name. Only load trusted locally trained joblib files.
See runs/review-query/pilot/phase7 for selection.json, report.json
and router.joblib. Predictions are stored in predictions.jsonl.

For the train-selected subsets of 3, 5 and 8 strategies, single-label logistic
regression excludes unresolved samples and predicts the first successful arm.
One-vs-rest logistic regression includes all 600 rows with an independent
Hit@3 target per arm. Features are training-only word TF-IDF or frozen MiniLM.
Subtract 0, .025, .05 or .10 from predicted success for each E–H action.
Select by validation Hit@3, then lower planner share, then MRR. No pricing or
actual deployment latency is inferred. Rule uses BM25 for up to five words,
Dense for 6–13 and decomposition otherwise. Random uses seed 42.

Selected embedding multi-label model with five strategies scored 49/200
versus 59/200 fixed decomposition. Rule scored 65/200 but only 33/200 on
validation. The rule and learned comparisons both include zero in paired
product bootstrap intervals. Test outcomes have been seen in prior phases.

## Phase 8 · retrieval-aware routing and candidate reranking

Run `./experiments/review_query/run.sh phase8` offline with the cached MiniLM
models and Phase 5–6 artifacts. Use `./experiments/review_query/run.sh report8`
to reuse local features and candidate rerankings. Results live under phase8/
in the pilot directory. No chat calls. All policy outcomes are offline replay.

- A counts Hit@3 failures by the best observed rank and by Hybrid candidate reach.
- B uses query embeddings, initial score distributions, BM25/Dense agreement,
  retrieval features or combined inputs with the five Phase 6 strategies.
- C predicts whether switching Dense or Hybrid to decomposition creates a new
  Hit@3, or regresses the signed Hit@3 or reciprocal rank gain. Validation
  selects by Hit@3 then lower LLM share then MRR. The cost variant subtracts
  0.05 times planner share. All retrieval-based policies require initial local
  scoring. Share is a proxy, not measured online savings.
- D freezes Hybrid top ten. Expansion reuses original dense evidence.
  Facet CrossEncoder averages two facet-specific scores on each facet's best
  dense passage. Coverage ranks by the lower of these two maximum similarities.
  All three preserve the tail. This tests local scoring without an LLM judge.
- matched computes the expected hits under uniform permutation of the chosen
  actions, retaining their counts. Intervals resample products within categories.
  The pilot test set has been examined repeatedly. Treat comparisons as exploratory.

Selected binary score policy hit 58/200 with 115 planner routes, versus 57.725
expected under permutation and 59 for fixed decomposition. Coverage gave 31%
on test but only 17% on validation. No reliable routing advantage established.

### Phase 9 — 검색 횟수와 추가 정보 통제

Phase 5 완료 후 `./experiments/review_query/run.sh prepare9`로 입력을 준비한다.
캐시가 없으면 GPT-5.4-mini API를 사용한다. 준비된 입력은
`./experiments/review_query/run.sh phase9`로 오프라인 평가한다.
결과는 `runs/review-query/pilot/phase9/{scores.json,rankings.jsonl}`에 저장된다.

기존 검증/테스트는 각 20개 상품에 200개 합성 질의다. 신규 카탈로그는 같은
전자제품 데이터에서 기존 상품 ID와 정규화 제목을 제외하고 5개 상품군별 20개씩
선정했다. 상품당 목적형 질의 하나를 생성했다. 각 카탈로그 안에서 리뷰 출처
상품을 상위 3개에 찾은 비율(%)을 비교한다. 기존 목적형 열은 테스트의 부분집합이다.

|방법|검증|테스트|기존 목적형 40건|신규 목적형 100건|
|---|---:|---:|---:|---:|
|Hybrid|19|27|35|28|
|원문 + 예측 확장문|24.5|24.5|27.5|28|
|원문 + 출처 리뷰 요약|24|27|30|28|
|원문 + 타 상품 리뷰 요약|19|25|27.5|35|
|원문과 재작성문 검색 결합|19.5|27.5|30|26|
|두 조건 검색 결합|25|29.5|32.5|23|
|두 조건 + 원문 재검색|20.5|30.5|37.5|28|
|두 조건 + 약한 조건 보강|24|29|32.5|28|
|두 조건 + 강한 조건 보강|25.5|30|37.5|27|
|상위 10개 재정렬 min|17|31|30|27|
|상위 10개 재정렬 mean|21.5|27|25|34|
|상위 10개 재정렬 max|24.5|25|30|28|

리뷰 요약은 구매 후 정보를 쓰는 진단용 대조군이다. 같은 분할과 상품군 내에서
다른 상품의 요약을 한 번씩 순환 배정했다. 단일 배정 결과로 무작위 요약이
유리하다고 판단할 수 없다. 신규 상품에서 출처 요약과 Hybrid 차이는 0%p
(상품군별 상품 복원추출 5,000회, 95% 구간 −7~+7%p)였다.
검색 횟수를 맞춘 두 조건 분해와 일반 2회 검색의 차이는 −3%p(−12~+6%p),
약한 조건 보강과 원문 재검색의 차이는 0%p(−5~+5%p)였다.
검색 횟수는 LLM 비용이나 지연 시간을 포함하지 않는다. 다중 비교 보정 전 탐색
결과이며 실제 검색 로그, 대체 상품 적합성, 타 도메인 일반화는 평가하지 않았다.
