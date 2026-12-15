# Evaluation Protocol · P4 이전 설계

2026-12-15. **현재는 프로토콜 초안이며 held-out 데이터·비교군 실행을 동결 완료했다는 뜻이 아니다.** 신규 수집·유료 평가·후기 외부 전송은 실행하지 않았다. 문제는 개발에 반복 사용한 문항으로 가설을 확인하는 순환과, 서로 다른 도구·예산의 비교를 피하는 것이다. 대안은 기존 회귀 반복, 새 합성 단순 분할, 원형·출처 단위 독립 평가다. 마지막을 선택하고 독립 인간 근거 판정을 주 검증으로 둔다.

## 1. 데이터 역할과 누출 방지

| 분할 | 현재 자료/역할 | 허용/금지 |
| --- | --- | --- |
| Development | 수기 계획·알고리즘 fixture, 기존 prototype 사례 | 정책·어댑터·가중치 결정 가능 |
| Regression | 초기16·후속12·120/132·128 열거 문항, 그 중 75개 부분실행 | 변경 영향만 검증. 일반화 성능 주장 금지 |
| Exploratory | 기존 실제 후기 순위/635 pooled 판정·36 assistant 주석·합성 대조·이번 4계획 | 현상과 라벨 기준 탐색. 독립 gold 아님 |
| Held-out | 현재 없음; 별도 작성·독립 주석·family 분리 필요 | 실행 전에 정책·primary contrast·예산·지표·분석 동결. 개별 결과로 구현 수정 금지 |

단순 문장 변형·상품명 교체·같은 구매 상황의 대조 쌍은 같은 family다. 요청 작성자/참여자, scenario family, 노출된 gold 후기 ID를 추적한다. 표현만 다른 문장을 train/test에 나누지 않는다. 전체 검색 코퍼스는 공통으로 접근 가능하지만 개발에 주석/열람된 근거를 독립 gold로 재사용했는지는 별도로 검토한다. 기존 `experiments/benchmark.py`의 exact-duplicate/family/evidence 검증을 재사용하되 새 범위·상황에 대한 의미적 누출 검토는 사람이 한다.

held-out 오류를 보고 정책을 바꾸면 그 평가판은 exploratory로 격하한다. 원본은 보존하고 새 독립 family를 마련하기 전 최종 점수를 다시 확정하지 않는다. 문항 추가/제외·결측 처리·채점 수정 이력과 이유를 모두 기록한다.

## 2. 라벨과 정답 단위

한 query는 `id, text, family, author_source, split, provenance, complexity`를 가진다. 실행기에는 text만 전달한다. gold에는 goal별 다음 정보가 필요하다.

| 라벨 | 작성 방법 |
| --- | --- |
| 목적·역할·scope·context | 원문만 본 두 주석자가 독립적으로 span, explicit/inferred, must/prefer/verify, 적용 상품/구성 요소·상황을 작성 |
| state=present/absent/unknown | 전체 고정 카탈로그와 충분한 근거를 검토. 검색 미회수만으로 absent를 만들지 않음 |
| eligible products와 부적격 사유 | 원문 목적을 충족하는 상품 집합, 제품별 필수 위반 근거, 미확인 속성을 분리 |
| evidence groups | (query,goal,product,requirement)별 대체 가능한 근거 묶음. source_id·정확한 quote·범위·극성·시점·환경, 근거 조합 의존성 |
| relevance grade | 0 무관/대상 오류, 1 일부 관련, 2 요구를 직접 판단할 수 있는 근거. 반증도 관련 근거다. |
| 정답 판정 상태 | SUPPORTED/CONTRADICTED/INSUFFICIENT/CONFLICTING/NOT_APPLICABLE. 경험은 개인 보고와 적합성 판단을 따로 기록 |
| 비교 정답 | 비교 속성·조건·각 상품 근거와 차이의 허용 주장 |

적격 부재는 **모든 대상**의 명확한 탈락 사유가 필요하다. 핵심 필수값이 미확인이면 unknown으로 둔다. 경험 gold의 ‘불충족’은 개인별 반증 한 건으로 제품의 보편적 실패를 확정하는 라벨이 아니다. 요청이 요구하는 증거의 강도·환경 일치·상반된 보고의 처리에 따라 adjudication한다. 대표성 근거가 없으면 비율·보장을 gold claim에 허용하지 않는다.

두 평가자의 최초 라벨과 불일치를 보존한다. 시스템 결과를 보지 않고 합의 라벨·이유를 만든다. 분류 일치율/κ와 미해결 비율을 보고한다. 미해결 문항은 사전 규칙대로 주분석 제외 수와 sensitivity를 함께 보고한다. 동일 LLM을 두 번 호출한 판정은 두 독립 인간 평가자가 아니다.

## 3. 비교군과 공정성

| 비교군 | 공통화할 것 | 상태 |
| --- | --- | --- |
| BM25/Dense/Hybrid | 코퍼스·상품 후보·K·source filters·후속 판정/응답 | 기존 검색 실험 어댑터 재사용 가능. 새 실행기에서 Dense/Hybrid parity 검증 필요 |
| Direct RAG | 원문 단일 질의·동일 source tools·모델·최대 추천 수 | `Discovery.direct`는 후기 위주 로컬 이식. 동등 도구의 강한 direct 비교 추가 필요 |
| QD/Hint-based | 원문 포함 분해·병합·rerank, 같은 근거/모델 | 기존 `Discovery.decompose/hints`는 근사 이식. 논문 완전 재현과 구분 |
| Static IntentRAG | 동결한 `RevisedDiscovery`, 기존 `IntentRAG`는 보조 component 기준선 | 현 소스·스냅샷 보존 |
| Generic agentic retrieval | 공통 catalog/spec/review tools·출처·응답 규칙·budget | ReAct/PlanRAG 식 비교 아직 미구현. P4 전 필수 구현 검증 |
| Structured/Dependency/Adaptive | 동일 Intent, RetrievalPort, ModelPort, Cell update, decision | 새 3모드 실행 가능. end-to-end 자동 해석 비교는 미실행 |
| 단순 비용 기준 | low-cost first/round-robin 또는 Adaptive-k/분해 할당 | 복잡한 정책의 필요성 확인용, 아직 P4 전 작업 |

검색 결과를 정답 상품 ID로 미리 제한하지 않는다. 모든 방식이 같은 카탈로그에서 후보를 찾는다. supplied IDs는 diagnostic oracle 실험에만 쓴다. 고정 3종 전체 열거를 ‘대규모 후보 생성 성능’으로 해석하지 않는다.

동일 예산 비교에서는 source-specific 접근, 문서 수, 중복 처리, 최대 LLM 호출/전체 토큰, 반환 추천 수를 맞춘다. 단순 도구 batch를 여러 cell call로 센 수치는 실제 네트워크 호출과 다르다. (1) 논리 검색 행동, (2) 포트 호출, (3) 실제 인덱스/HTTP 호출, (4) 읽은/모델에 전달한 문서를 별도 계수해야 한다. **현재 프로토타입은 포트 호출과 반환 문서, LLM 호출/토큰만 계수한다.** BM25 전 코퍼스 스캔량과 legacy batch 조회량까지 동등 계측한 비용 비교는 미완이다.

운영 비용 비교는 예산을 억지로 맞추지 않고 전체 planning/evaluation/generation의 모델 비용, 토큰, 지연을 실측한다. 모델 버전·temperature·출력 한도·인덱스·도구와 프롬프트를 기록한다. 캐시 hit와 cold run을 분리하고 실행 순서는 family별로 교대/무작위화한다. 자동 해석+생성 변동은 같은 시드가 보장되지 않으면 반복 생성 수와 분산을 사전에 정해 보고한다.

## 4. 지표 정의

`q`는 요청, `g`는 goal, `p`는 상품, `r`은 적용 요구, `d`는 source ID다. `S_qg`는 첫 추천 묶음(최대 2개), `E_qg`는 사람이 정한 적격 집합, `R_qgpr`은 직접 판단에 충분한 관련 source 집합, `D_qgpr@K`는 해당 cell이 K까지 회수한 중복 제거 출처다. 지표를 query macro와 goal/cell micro로 구분한다. 분모 0은 임의 0/1 대신 N/A와 유효 분모를 보고한다.

| 지표 | 수학적 정의 | 단위·라벨·평가 방식 |
| --- | --- | --- |
| Goal Fulfillment (주 지표) | present 요청에서 평균 `1[모든 g: S_qg ∩ E_qg ≠ ∅]` | query. 원문 목적·gold 적격을 인간 독립 판정. goal 평균은 보조 |
| Hard Constraint Satisfaction | `Σ_(q,g,p∈S) 1[gold의 적용 must 모두 충족] / Σ |S|` | 반환 상품. gold unknown은 true로 세지 않고 별도 strata. 예측 unknown을 gold와 혼동하지 않음 |
| 부적격 추천률 | `Σ 1[p가 gold must 하나 이상 위반] / Σ |S|` | 반환 상품. 무추천으로 지표를 좋게 만드는 문제를 주 완수율과 함께 해석 |
| Hit@K | `mean 1[D@K ∩ R ≠ ∅]` | 판정용 관련 근거 cell, 지지와 반증 포함 |
| Recall@K / Evidence Recall | `mean |D@K ∩ R| / |R|` | source 단위. pooled labels 불완전이면 known-evidence recall로 명명, 전체 recall 주장 금지 |
| nDCG@K | `DCG@K / IDCG@K`, `DCG=Σ_i (2^grade_i−1)/log2(i+1)` | gold relevance 0/1/2, 상품×요구. 부정 문서도 직접 반증이면 grade2 |
| Evidence Coverage | `Σ 1[필요 evidence group을 적절한 범위·극성으로 충족] / #필요 groups` | 요청×상품×요구의 gold 필요 묶음. 여러 대체 source 또는 AND 묶음을 허용. 단순 문서 존재와 다름 |
| Scope Accuracy | `#정확한 (r,entity,product,context) 적용 결정 / #gold 및 예측 적용 결정의 합집합` | 집합 일치(Jaccard)와 link precision/recall도 보고. 존재하지 않는 scope 추가를 벌점 |
| Unsupported Claim Rate | `#제시 근거가 실질적으로 함의하지 않는 material claims / #전체 material claims` | 문장/구조화 claim. 제품·환경·극성·수치·출처를 사람이 검토. 인용문 substring 검사만으로 채점 금지 |
| Recommendation Relevance | `mean gold relevance(p,q,g)` | 반환 상품의 graded 0/1/2를 2로 나눠 정규화. 필수 위반 상품은 0. 완수율과 별도 |
| 보류 precision/recall | `TP_unknown/(TP_unknown+FP_unknown)`, `TP_unknown/(TP_unknown+FN_unknown)` | gold insufficient인 요청의 올바른 insufficient 응답. no_match를 별도 confusion class로 유지 |
| no-match 정확도 | `#gold absent에서 no_match / #gold absent` | 전 카탈로그 부적격을 확인한 gold만 포함. present/unknown에 대한 잘못된 no_match도 보고 |
| 비교 근거 적절성 | `#정확한 상품 귀속·동등 조건·충분한 출처의 비교 claims / #비교 claims` | 비교 claim, 독립 인간 판정 |
| 비용 | 포트/실제 retrieval calls, distinct/전달 docs, LLM calls, input+output tokens, elapsed seconds | query. 전체 planning/판정 포함. median/p95, 평균과 실패도 보고 |
| Coverage per Budget | `Σ 충족 groups / Σ consumed budget` | 호출·문서·토큰 각각 분리. 0비용은 N/A. fixed cap별 coverage/완수율 곡선이 주 효율 분석 |

시간 예산은 포트 계약으로 한정되며 강제 취소를 구현하지 않은 로컬 결과를 hard SLA로 보고하지 않는다. 동일 근거를 두 요구의 모델 판정에 다시 전달하면 토큰 비용에는 둘 다 포함한다. distinct source 수와 문서 전달 수를 혼동하지 않는다.

## 5. 단일 요소 ablation과 실패 진단

| 조작 | 대응 질문 | 고정 요소·우선 분석 strata |
| --- | --- | --- |
| after 취득 edge만 제거 | RQ2 | if_supported의 조건부 적용은 그대로. IR·점수·상태·판정·예산 동일. 선행 후보 확인이 필요한 요청 |
| 최대 시도=1 | RQ3 | 첫 행동 선택·IR·state 동일. 최초 insufficient/conflicting 요청 |
| utility/cost의 cost를 1로 | RQ4 | 그 외 가중치 동일. 공식+경험 혼합 요청과 실제 시간·토큰 비용 |
| scope를 전역으로 평탄화 | RQ1 | 같은 역할·질의·판정/예산. 여러 상품·구성 요소 적용 요청 |
| must/prefer 구별 제거 | RQ1 | scope·근거 상태 동일. 필수/선호 대조 family |
| 상태를 doc list로만 소비하는 scheduler | RQ3 | 안전한 최종 decision은 공유; 검색 중 상태 참조만 제거. 부족/충돌/기회비용 strata |

마지막 조작은 별도 scheduler로 구현해야 하며 현재 3모드만으로 끝냈다고 주장하지 않는다. 같은 gold safety 정책까지 제거하면 위험 응답 규칙의 차이와 검색 정책의 차이가 섞인다. 각 ablation은 자동 변환의 의미와 변경 필드를 manifest에 기록하고 동등성 단위 검사를 먼저 통과해야 한다.

oracle IR, oracle evidence, gold decision replay를 **보조 진단**으로 둔다. 자동 IR 실패 후 oracle IR에서 회복하면 해석 관련 원인, gold evidence에서 회복하면 회수/근거 판정 관련 원인, 충분한 근거를 주고도 실패하면 추론/결정 관련 원인이다. 이들은 인과적 귀속의 완전한 증명이 아니며 별도 오류 주석으로 대조한다. transport failure와 inference failure trace도 별도 집계한다.

## 6. 복잡도·통계·동결

complexity는 하나의 점수로 바로 합치지 않고 `(요구 수, 적용 범위 수, after 깊이/edge 수, 소스 종류 수, 경험 필요 여부, 후보 수, 초기 해석 불확실성, gold 충돌 가능성)` 벡터로 사전 주석한다. 문장 길이는 보조 변수다. 비용이 많이 든 시스템 출력으로 복잡도를 사후 정의하지 않는다.

primary contrast는 B 대비 D, primary 품질은 present query의 Goal Fulfillment, safety는 위반률/UCR, 주 효율은 고정 문서/토큰 cap별 품질 곡선으로 사전 등록한다. 역할/범위의 독립 효과는 QD 대비 구조화 RQ1 비교다. family 단위 paired bootstrap 95% CI와 승/패/동률을 보고한다. 다중 contrast는 보조로 표시하고 다중비교 규칙을 사전 확정한다. 개발 pilot으로 필요한 family 수와 검출 가능한 최소 효과를 정한 뒤 최종 표본 수를 확정한다. 지금 임의 표본 수/유의성을 만들어 완료 처리하지 않는다.

동결 manifest는 요청·gold·분할·코퍼스·source/프롬프트·모델/설정·비용 한도·비교군/ablation 구현·지표 버전·제외 규칙·분석 seed를 SHA-256으로 묶는다. gold는 실행기에서 분리 보관한다. 최종 개별 결과를 열기 전 독립 라벨 검토와 비교군 parity check를 끝낸다.

## 한계와 실행 경계

현재 3종의 비공개 로컬 표본은 실제 공식몰 전체와 사용자 분포를 대표하지 않는다. 인간 독립 라벨 0인 상태에서 LLM judge 점수를 최종 성능으로 사용하지 않는다. 신규 요청/후기 수집, 외부 전송, 유료 대규모 실행이 필요하면 구체적인 자료·도착지·호출량·비용 상한을 준비한 뒤 사용자 판단을 요청한다. P0–P3 구현 검증은 이 경계 없이 로컬에서 수행했다.
