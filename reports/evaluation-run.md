# 2026-12-12 평가 재현 및 재개

프로젝트 루트에서 실행한다. 이번 실행은 `runs/eval-20261212`다. freeze.json은 원본 입력과 연결표의 SHA-256, manifest.json은 단계별 명령과 실행 상태를 담는다. 사람에게는 해당 블라인드 묶음만 배부한다.

## 로컬 재현

아래에서 R은 존재하지 않는 새 디렉터리여야 한다. 원본 자료는 README의 고정 스냅샷을 사용한다.

```sh
R=runs/eval-repeat
P=.venv/bin/python
$P -m experiments.freeze_evaluation "$R"
$P -m experiments.evaluation_packets retrieval "$R"
$P -m experiments.evaluation_packets answers "$R"
$P -m experiments.holdout "$R" freeze
$P -m experiments.holdout "$R" oracle
$P -m experiments.holdout "$R" regression
$P -m experiments.study_packets "$R"
$P -m experiments.study_score "$R"
$P -m experiments.system_replay --output "$R/p1/replay.json"
$P -m unittest discover
```

로컬 인코더 캐시가 있는 환경에서는 아래 명령으로 검색 순위까지 다시 계산한다.

```sh
uv run --locked --offline --with 'sentence-transformers==5.1.2' --with 'snowballstemmer==3.0.1' python -m experiments.retrieval "$R/inputs/reviews.jsonl" "$R/p0/reranked.json"
cmp "$R/p0/reranked.json" "$R/inputs/comparison.json"
```

## 모델 승인 후

해당 서비스에 영어 후기 원문과 인용 답변을 전송하는 승인, 엔드포인트, 허용된 모델 ID, 호출 예산이 필요하다. API 키는 환경 변수로만 주입한다. 채점자마다 LLM_BASE_URL, LLM_MODEL, LLM_API_KEY를 설정한 별도 환경에서 실행한다. 기본 1,294회는 검색 635×2회와 답변 24회이며 파일럿을 포함한다. 형식·호출 오류는 각 항목 최대 2회 추가 시도한다. 두 채점자의 독립 호출 기록에는 모델 ID와 프롬프트 해시가 남는다. 같은 모델을 쓰는 경우 독립 호출 간 일치로 해석한다. 합의는 별도다.

```sh
R=runs/eval-20261212
P=.venv/bin/python
# ROLE을 grader1, grader2, answers 각각으로 설정하고 해당 환경에서 실행
$P -m experiments.blind_rating "$R" "$ROLE" --model "$LLM_MODEL" --approved-review-transfer --limit 3
$P -m experiments.blind_rating "$R" "$ROLE" --model "$LLM_MODEL" --approved-review-transfer
# 합성 질문만 전송. 8개 계획을 모든 방식이 공유
$P -m experiments.holdout "$R" live --model "$LLM_MODEL"
$P -m experiments.holdout "$R" cached
```

각 역할 폴더의 번호별 JSONL은 원응답·오류·시도 번호·지연을, JSON은 최초 유효 판정을 보존한다. 같은 명령으로 재개한다. 3건 파일럿에서 형식과 실제 인용을 확인한다. 본실행 중 재시도 소진 시 빈 행으로 남는다. p0/ratings/consensus.csv는 불일치 index만 기존 5열로 작성하고 note는 `판정 주체 | 합의 근거`로 기록한다. 사람 감사 표본과 합의 판정에 같은 사람이 참여했다면 독립성 제한을 함께 기록한다.

## 사람 검토와 집계

- P0는 p0/human-status.json이 가리키는 random 표와 동명의 JSON을 사용한다. 3모델×3목적에서 각각 5건, 시드 20261212다. difficult 표는 현재 불일치와 미판정의 합집합이다. 자동 채점 후 다시 생성한다. 두 표의 분모를 따로 보고한다. 초기 평가자별 오류율도 확인할 수 있다.
- P1은 p1/packets.json과 p1/human/의 평가자별 답변·주장·목적 쌍 표를 제공한다. 인용 주장 외에 검증 가능한 주장이 있으면 행을 추가한다. 주장은 supported, partially_supported, unsupported, contradicted로 판정하고, 각 쌍은 sufficient, withheld, empty로 기록한다. 답변 단위 독립 판정은 experiments/p1.md 기준을 따른다.
- P2는 p2/intake.csv, tasks.json, allocation0.csv, allocation1.csv, sessions.csv와 instructions.md를 사용한다. 실제 요청·참여·세션 측정은 미완료다. 바람 속 보행 중 송화 연구는 재개 대상에서 제외했다.

```sh
$P -m experiments.evaluation_packets audit "$R"
$P -m experiments.judge "$R/p0/ratings" "$R/inputs/reviews.jsonl" "$R/inputs/comparison.json"
$P -m experiments.study_score "$R"
```

이번 실행에서 네트워크 없이 두 역할에 각 3건의 형식 시험을 수행했다. 잘못된 응답 1개를 거부한 뒤 재시도 1회로 진행했고, 같은 역할을 재개했을 때 추가 호출은 0회였다. 임시 형식 시험 데이터는 실험 판정에서 제외했다. 카탈로그·후기 원본과 기존 검토표·응답의 복사본 해시를 원래 경로와 대조했다.

## 후속 실행 · 어간 BM25와 답변 범위

새 실행 폴더는 `runs/eval-continuation-20261212`다. 최초 동결본과 동일한 8개 질문을 사용했다. 실행별 입력 해시는 freeze.json, 진행·오류는 manifest.json에 기록했다.

```sh
R=runs/eval-continuation-20261212
uv run --locked --with 'snowballstemmer==3.0.1' python -m experiments.holdout "$R" regression --stem
uv run --locked --with 'snowballstemmer==3.0.1' python -m experiments.holdout "$R" oracle --stem
.venv/bin/python -m experiments.evaluation_packets answers "$R"
```

api.openai.com의 gpt-6-luna에 대한 후기·인용 전송 및 1,294회 기본 채점, 오류 항목당 최대 2회 재시도는 승인됐다. 이 실행 환경에서 도메인 이름 해석에 실패했다. 합성 계획 1건과 검색 판정 첫 항목 3회가 모두 HTTP 전송 전에 중단됐다. 유효 모델 응답은 0개다. 네트워크가 가능한 실행 환경에서 동일 폴더로 재개한다. 첫 검색 항목은 시도를 소진해 미판정으로 보존한다. 세 역할의 파일럿은 각 3개 유효 응답을 검사한다. grader1에서는 첫 항목을 건너뛰도록 --limit 4를 사용하고, grader2와 answers는 --limit 3을 사용한다. 본실행 전 파일럿의 인용과 형식을 확인한다. 모델·엔드포인트·예산은 기존 승인을 따른다.

## Veloper 모델 후속 실행

새 실행 폴더는 `runs/eval-llm-20261212`다. Veloper의 로컬 설정에서 승인된 `api.openai.com`과 `gpt-6-luna`를 읽었다. 키는 기록하지 않았다. `freeze.json`은 원본 입력과 연결표, `p1/design.json`은 합성 질문의 SHA-256을 기록한다. 역할별 `spec.json`, `commands.jsonl`, 번호별 JSONL은 프롬프트 버전, 입력 해시, 명령, 응답, 시도·오류·지연을 담는다. 아래 명령은 호환되는 실행 폴더에서 완료 판정을 재사용한다.

```sh
R=runs/eval-llm-20261212
P=.venv/bin/python
for ROLE in grader1 grader2 consensus random difficult answers; do
  $P -m experiments.blind_rating "$R" "$ROLE" --model gpt-6-luna --approved-review-transfer --workers 8
done
$P -m experiments.holdout "$R" live --model gpt-6-luna
$P -m experiments.holdout "$R" cached
$P -m experiments.judge "$R/p0/ratings" "$R/inputs/reviews.jsonl" "$R/inputs/comparison.json"
$P -m experiments.rating_summary "$R"
$P -m experiments.system_replay
$P -m unittest discover
```

두 최초 검색 판정, 합의, 무작위 재판정, 어려운 사례 재판정은 같은 모델의 독립 호출이다. 합의 요청에는 앞선 판정을 넣지 않았다. 재판정 표의 일치율은 최초 판정자별로 계산했다. `p0/rank-summary.json`의 pooled nDCG는 검토 풀이 완전히 판정되고 이상적 DCG가 양수인 모델·목적에서 계산한다. 직접 근거 적중은 관련도 2가 하나 이상인 순위의 수이며, 관련도 2가 없고 빈 판정이 있는 순위는 적중 여부를 미확정으로 기록한다.

답변 채점에서 v1은 목적 코드를 번역한 사례가 발생했고, v2는 범위 밖 렌더링 주장을 범위 내 목적으로 귀속하는 사례가 발생했다. 두 실행의 최초 응답은 `p1/answers/`, `p1/answers-v2/`에 보존했다. v3는 렌더링된 주장에 연결된 상품·목적·후기 ID를 그대로 사용하도록 명시한다. 전체 답변의 v3 집계는 `p1/semantic-summary.json`에 있다.
