# IntentRAG 실험 실행서

## 실험 ID와 공통 코드

실험 기록과 실행 코드를 이 목록의 ID로 연결한다. E 번호는 연구 질문의 비교 설계이며, P 번호는 개발 단계 실험 묶음이다. 현재 평가 명령은 [평가 재현 문서](../reports/evaluation-run.md)에 있다. 초기 실험의 보관 위치와 테스트 명령은 [아카이브](../archive/README.md)를 참조한다.

| ID | 목적 | 공통 코드와 실행기 | 기록 |
|---|---|---|---|
| E1 | 경로별 실행 후 고정 경로 선정 | `routes.py`, `run.py`, `retrieval.py` | [검색 비교](retrieval.md) |
| E2 | IntentRAG와 고정 경로·선택기 비교 | `routes.py`, `multi.py`, `retrieval.py` | [검색 비교](retrieval.md) |
| E3 | 선행 상품 ID 전달 효과 분리 | `routes.py`, `binding.py`, `system_replay.py` | [검색 비교](retrieval.md) |
| P0 | 목적 추출·조건·원문 근거 검증 | `purpose_guard.py`, `holdout.py`, `blind_rating.py` | [P0 결과](p0.md) |
| P1 | 답변 근거와 평가 자료 준비 | `evaluation_packets.py`, `blind_rating.py`, `study_packets.py` | [P1 절차](p1.md) |
| C | 복합 의도 실행·검증 | `compound.py`, `compound_run.py`, `compound_check.py` | [복합 의도](../archive/experiments/compound.md) |
| R | 검색 회귀·데이터 검증 | `benchmark.py`, `retrieval.py`, `sony_mixed.py` | [검색 회귀](retrieval.md) |
| EP | 2026-12-15 근거 계획 알고리즘의 로컬 행동 검증 | `evidence_prototype.py` | [구현 검증](../reports/evidence-planning-prototype.md), [연구 평가 프로토콜](../docs/evidence-planning/evaluation.md) |

공통 실행 경로의 입력·로그 형식은 `run.py`와 `routes.py`를 기준으로 한다. 세부 분석과 데이터 준비기는 각 실험 ID의 표에 적힌 모듈을 사용한다. 새 결과는 `runs/<ID>-<짧은이름>` 아래 저장하고, 결과 파일에는 같은 ID를 붙인다. 기존 `runs/` 결과는 재명명하지 않는다.

[최신 P0 실험](p0.md) · [저장 응답 재현](p0_protocol.md)

이전 실험의 코드와 결과는 [아카이브](../archive/README.md)에 있다. 아래 초기 실험 명령은 기존 비교를 재현할 때 사용한다.

## 1차 실험

[연구 계획서](../archive/plans/research_roadmap.md) · [실제 표본 처리 기록](../archive/experiments/results/amazon-sample.json) · [실제 표본 P0](../archive/experiments/results/amazon-audit.json) · [합성 RQ 보고서](../archive/experiments/results/synthetic-rq.json)

[후속 실험과 전체 데이터 실행법](../archive/experiments/followup.md) · [실제 LLM 선택기](../archive/experiments/multi.py)

## 실행

프로젝트 루트 intentrag에서 Python 3.11과 uv를 사용한다. 실행마다 새 출력 경로를 지정한다. runs에는 검토용 원문이 포함되므로 로컬에만 둔다.

```sh
uv sync --locked
uv run --locked python -m unittest discover -v
uv run --locked python -m archive.experiments.run experiments/demo.json runs/my-rq
uv run --locked python -m archive.experiments.pilot_demo runs/my-contract
uv run --locked ruff check pilot/sony experiments tests
```

마지막 합성 파일럿은 3가지 입력 패턴을 반복한 12건으로 두 채점 파일까지 생성한다. advance는 조건식 테스트 결과다. 독립 시험이나 사람의 평가 결과로 사용하지 않는다.

## 기술 RQ와 관찰

[입력](demo.json)의 products는 ID·가격·기능·통화 평가 순이다. queries는 분할·원형·유형·질의·필수 사실 ID 순이다. CA는 A의 가격, RA는 A의 통화 평가다. 모델 ID는 공백으로 구분한다. 현재 [실행기](routes.py)는 제한된 한국어 패턴을 읽고 원본 순서로 후보를 가져온다. 가격·기능은 카탈로그에서만 필터링한다. 소스별 최대 2건씩 또는 단일 호출 4건까지다. 두 소스 병렬 조회는 스레드를 사용한다. 생성 모델 호출은 없고 답변은 구조화된 사실을 이어 붙인다.

[분석기](../archive/experiments/run.py)는 개발 4건에서 고정 경로를 선택한다. 시험 6건은 원형 4개다. 응답의 사실 ID 집합과 필수 집합이 같고 상품 귀속과 조회 값이 일치해야 통과한다. 자유 서술의 질과 복수 정답 조합은 평가하지 않는다.

| 질문 | 조작과 판정 | 합성 시험에서 관찰한 결과 |
|---|---|---|
| RQ1 · E1 | 통합·카탈로그·후기·병렬·순차를 실행한다. 성공 동률이면 호출 수가 적은 경로를 선택한다. | 개발 최선 순차 6/6, 사후 최선 6/6. 완수율 개선 여지는 0이다. |
| RQ2 · E3 | 계획을 재사용하고 후보 ID만 차단한다. 명시 ID는 유지하고 ID가 없으면 전역 후기를 검색한다. | 전달 6/6, 차단 5/6. 의존형 2건 중 저지연 요청에서 E·F 대신 A·B 후기가 검색됐다. 독립형 2건은 동률이다. |
| RQ3 · E2 | 규칙 기반 IntentRAG를 고정·통합 및 LlamaIndex 선택기와 비교한다. | IntentRAG 6/6, 순차 6/6, 통합 5/6, 선택기 5/6. 고정 대비 이득 회수율은 분모가 0이라 null이다. |

IntentRAG의 평균 검색 호출 수는 1.67회, 순차는 2회였다. LlamaIndex 0.14.26의 EmbeddingSingleSelector에 가격·공식·후기·통화의 이진 특징과 세 선택지(카탈로그, 후기, 병렬)를 제공했다. 후속 실험에서 실제 LLM 다중 선택기를 별도로 실행했다. 기계적 순서와 작은 합성 데이터가 결과에 영향을 준다. 특히 상품 순서를 바꾸면 ID 전달의 이득도 바뀔 수 있다. 모델 성능이나 일반적인 우열을 추정할 수 없다.

report.json에 유형별 완수율, 필수 근거 충족률, 검색 호출 수, 지연 중앙값·p95와 원형별 paired bootstrap 95% 구간(시드 42, 2,000회)을 기록한다. 지연은 로컬 1회씩의 관측치다. trace.jsonl에서 질의·계획·인자·조회 결과·답·오류를 확인한다.

## 실데이터 P0

[전체 실행 결과와 명령](../archive/experiments/followup.md)을 기준으로 한다. 초기 표본에서는 본체가 없었지만 전수 조사 후 [대응표](../pilot/sony/models.csv)에 7개 변형을 등록했다. 사람의 검토 전이므로 audit의 valid=0은 미채점 상태다. [AI 예비 판정](../archive/experiments/results/sony-screen.json)은 별도 기록이다.

1. 전체 배포본을 쓸 때는 고정 리비전의 두 JSONL 경로로 교체한다. --full은 전수 입력임을 실행자가 확인한 경우에만 붙인다. 고정 배포본의 파일 길이 및 SHA-256을 확인한다.
2. titles.jsonl 및 observed.csv(연결 행이 있을 때 생성)를 대조한다. 모델·개별 ASIN·parent ASIN·색상·상태·검증 출처를 CSV에 기록한다. 상태는 accept, exclude, hold 중 하나다. 검증 후 --mapping 경로를 지정해 새 폴더로 다시 추출한다. 모델명 정규식 밖의 상품은 수동 검토가 필요하다.
3. audit 실행 후 labels.csv의 순서를 유지하며 wind, walking, reaction은 yes/no/unknown, direction은 send/receive/both/unknown, polarity는 positive/negative/mixed/unknown으로 채운다. quote에는 원문 구절을 넣는다. 후보 전부와 미검출군 모델별 최대 30건을 검토한다. 다시 audit을 실행한다.
4. 바람 속 송화와 상대 반응을 입증한 독립 작성자가 모델당 2명 이상인 모델이 최소 2개여야 한다. 미판정이나 표본에서 찾은 미검출이 남으면 중단한다. 미검출 시 규칙을 수정하고 새로 추출한다.

## P1 독립 평가

P0 통과 후 아래 명령을 순서대로 실행한다. tag는 영어 표현 기반의 보수적인 규칙이다. 한 후기 안의 다른 상황을 혼동할 수 있어 독립 근거 검토가 필요하다. prepare 전에는 해당 실행 폴더에 queries.jsonl과 gold.jsonl을 각각 한 줄 한 객체로 준비한다. 예시는 형식 설명용이다.

```json
{"id":"q1","family":"f1","models":["WF-C500"],"text":"바람 부는 길에서 걸을 때 상대가 잘 듣나요?","conditions":["wind","walking"]}
```

```json
{"id":"q1","state":"unknown","allowed":[]}
```

상태는 present, absent, unknown이다. present만 허용 모델 목록을 갖는다. 일반 통화의 conditions는 빈 배열이다. models와 conditions는 두 방법이 공유하는 사전 해석이다. 기준은 후기 키 순, 실험군은 같은 환경 우선 후 키 순이다. 반례 표시 규칙은 공통이다.

```sh
# tags.jsonl이 없는 새 추출본에서만 실행
uv run --locked python -m archive.pilot.sony.tag runs/full
uv run --locked python -m archive.pilot.sony.compare prepare runs/full
uv run --locked python -m archive.pilot.sony.compare score runs/full
```

prepare는 입력과 출력의 해시를 동결한다. 두 평가자에게 방법 키를 제외한 blind.jsonl과 독립 근거표를 제공한다. score 전에 grader1.jsonl과 grader2.jsonl을 아래 형식으로 작성한다.

```json
{"index":0,"screen":true,"evidence":true,"hit":false,"violation":false}
```

화면, 근거, 적합 후보 포함, 필수 조건 위반을 각각 판정한다. base 및 env 배열은 공동 통과 수·후보 포함 수·위반 수 순이다. 최초 판정이 다르면 해당 index의 합의 결과와 사유(reason)를 같은 형식으로 consensus.jsonl에 별도 기록할 수 있다. 최초 판정 두 파일은 유지한다. 초기 일치 건수, 불일치와 미해결 건수를 따로 보고하며 미해결 행은 통과에서 제외한다. 독립 12건, 통과 순증 2건 이상, 적합 후보 포함 비감소, 실험군 위반 0건, 미해결 0건이면 advance를 허용한다. 상태별 4건은 balanced 값으로 보고하는 표집 목표다. 실제 고객 평가는 별도로 수행한다.
