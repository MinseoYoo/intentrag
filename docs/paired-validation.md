# 기존·개편 구현의 새 요청 및 근거 검증

experiments.revised_comparison은 같은 요청을 두 구현으로 실행하고 기존 채점기로 자동 점수를 계산한다. experiments.comparison_report는 저장 결과에서 상품·상태·점수의 diff와 블라인드 근거 검토 패킷을 만든다. 사람 판정은 입력된 값으로만 집계한다.

## 1. 요청과 정답 동결

docs/large-evaluation.md 형식으로 JSON 또는 JSONL을 준비한다. 각 요청에 id, message, group, family, provenance, gold를 기록한다. 시스템 응답을 보기 전에 전체 고정 카탈로그를 검토해 허용 상품과 필요한 근거를 결정한다. 같은 의도의 표현 변형이나 의미 대조 요청에는 같은 family를 사용하고, group에는 paraphrase 또는 contrast 등 구분을 기록할 수 있다.

독립 요청의 작성 경위는 provenance에 실제대로 기입한다. 기존 128문항 합성 회귀셋을 사용할 때는 synthetic 성격을 유지한다. family 공동 성공은 묶음의 모든 요청이 통과했는지 보는 지표이며, 의미를 제대로 해석했는지 자체를 증명하지 않는다.

```sh
.venv/bin/python -m experiments.revised_comparison --cases /absolute/path/new-cases.jsonl --validate-only
.venv/bin/python -m experiments.revised_comparison --cases /absolute/path/new-cases.jsonl --output runs/holdout-comparison
```

## 2. diff와 검토 패킷 생성

```sh
.venv/bin/python -m experiments.comparison_report prepare --results runs/holdout-comparison/results.json --cases /absolute/path/new-cases.jsonl --output runs/holdout-review
```

현재 완료한 16문항으로 도구를 확인할 수도 있다.

```sh
.venv/bin/python -m experiments.comparison_report prepare --results runs/revised-value-ranking-v2-16/results.json --output runs/review-example
```

출력은 다음과 같다.

| 파일 | 용도 |
| --- | --- |
| diff.csv | 문항별 승패, 상품 추가·제거, 응답 상태, 오류 |
| comparison.json | 자동·사람 점수의 쌍별 차이, 유형별 결과, family 공동 성공 |
| comparison.md | 읽기용 요약 표 |
| blind.jsonl | 시스템 이름을 숨긴 요청·응답·조회 근거와 제공한 정답 |
| review.csv | 빈 사람 검토 양식 |
| private-map.json | review_id와 시스템을 잇는 평가 관리자용 매핑 |
| frozen-results.json, packet-manifest.json | 검토 시점의 결과 스냅샷과 해시 |

평가 파일을 지정하면 실행 manifest와 대조해 실제 평가에 사용한 정답과 일치하는지 확인한다. 패킷은 새 폴더에만 생성한다. 실행 중 결과의 일부를 패킷으로 만든 경우 completed_cases와 planned로 완료 범위를 확인하고, 추가 완료분은 새 패킷에 담는다. 자동 차이는 두 구현이 모두 완료한 같은 문항에서 계산한다.

## 3. 블라인드 근거 판정

검토자에게 blind.jsonl과 복사한 review.csv를 제공한다. private-map.json, diff.csv와 자동 점수는 평가 관리자가 보관한다. 모델 이름을 숨겨도 문체로 구현을 추정할 가능성은 남아 있다.

각 행에 reviewer와 다음 값을 입력한다.

| 필드 | 판정할 내용 |
| --- | --- |
| purpose_met | 원래 목적과 필수 조건을 충족한 응답인가? |
| claims_supported | 인용 원문이 주장·사용 환경·통화 방향을 뒷받침하는가? |
| attribution_correct | 상품과 사양·후기가 올바르게 연결돼 있는가? |
| uncertainty_appropriate | 미확인·근거 부족·일치 상품 부재·대안을 적절히 표현했는가? |

값은 pass, fail, na다. purpose_met는 pass/fail이어야 한다. 추천 상품이 있으면 claims_supported와 attribution_correct도 pass/fail로 채점한다. 추천 없이 올바르게 보류한 경우 등 해당 주장이 없을 때 na를 사용할 수 있다. 코드에는 새 사람 판정을 미리 채우지 않았다.

복수 검토자는 각각 다른 reviewer 값을 사용한다. 동일 항목에서 평가자 의견이 다르면 disagreement로 남고 집계에서 보류한다. 근거를 대조해 합의한 최종 판정 파일을 별도로 만들 수 있다. 한 명만 판정하면 해당 검토 결과로 집계되고, 검토자 수를 함께 기록한다.

## 4. 사람 판정까지 포함한 diff 집계

```sh
.venv/bin/python -m experiments.comparison_report summarize --packet runs/holdout-review --review /absolute/path/reviewer1.csv --review /absolute/path/reviewer2.csv
```

사람 평가의 통과는 purpose_met가 pass이고 다른 항목에 fail이 없는 경우다. 동일 문항의 두 구현이 모두 판정된 경우에 사람 점수 차이를 계산한다. 미입력과 불일치는 별도 개수로 남긴다. 자동 점수와 사람 점수의 차이를 비교하면 제품을 맞혔지만 근거가 부족한 응답을 확인할 수 있다.

## 검증 상태

현재 16문항의 실제 결과로 패킷을 생성해 자동 점수 14/16 대 16/16, 개편 2승·0패를 재현했다. 사람 판정은 32개 응답 모두 미입력이다. 실행 도구의 검증에 기존 개발셋을 사용했으며 새 독립 요청 수집이나 사람 판정을 완료한 결과로 해석할 수 없다.

이 도구는 새 요청 평가, 근거 의미 검토, 표현·의미 대조 묶음 및 이전·현재 결과 비교를 지원한다. 구성 요소 제거와 강한 기준선은 해당 실행 결과를 별도로 생산하고, 같은 문항·정답·모델·조회 예산 아래에서 비교해야 한다.
