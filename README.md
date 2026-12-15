# IntentRAG

IntentRAG는 **브랜드 공식몰에서 상품명이 없는 자연어 구매 요청을 받아, 첫 응답에 상품과 근거를 제공하는 상품 탐색 시스템**을 연구하는 프로젝트입니다. 아래 Python 후기 검색 라이브러리와 상품 탐색 실행기는 그 구성 요소인 연구 프로토타입입니다. 하나의 질문에 여러 비교 목적이 들어오면 목적마다 상품 조건을 따로 적용합니다. 예를 들어 두 이어폰의 착용감을 비교하면서 연결 안정성은 멀티포인트 지원 모델에 한해서 물을 수 있습니다.

현재 버전은 Sony **WF-1000XM4, WF-C500, LinkBuds S**를 대상으로 하는 연구 프로토타입입니다. 한국어 질문에서 착용감·운동 중 고정력·연결 안정성을 계획하고 영어 후기를 검색합니다. 호출자가 카탈로그와 후기, 모델 호출 함수를 제공합니다.

## 현재 구현과 35문항 예비 비교

`ProductDiscovery`는 기존 고정 워크플로우인 `RevisedDiscovery`의 별칭입니다. 자연어 요청을 구매 목적·필수 조건·선호로 구조화하고, 공식 사양으로 후보를 확인한 뒤 BM25 후기 검색과 LLM 경험 판정을 거쳐 추천합니다. `intentrag.evidence.EvidenceDiscovery`는 근거 상태와 제한적 재조회를 추가한 별도 연구 경로입니다.

35문항 예비 비교에서 기존 구현과 새 경로는 평가 가능한 24문항에서 Hit@2 **16/24 대 10/24**였고, 새 경로는 **1승·7패·16무**였습니다. 새 구조의 우위는 확인하지 못했습니다. 이어폰 대상 표현과 스냅샷의 매핑 불일치, 계획 스키마 오류 등이 섞여 있어 알고리즘 효과와 구현 오류를 구분해야 합니다. 후기 정답은 실행 전 LLM 임시 판정이며 독립 인간 gold가 아닙니다.

[35문항 결과와 제한](reports/pilot35-results.md) · [집계 JSON](reports/pilot35-summary.json)

```sh
# 준비만 수행: API 호출 없음. 실제 후기 코퍼스는 로컬에 별도 준비해야 합니다.
.venv/bin/python -m experiments.evidence_pilot35 --output runs/pilot35
# 설정된 모델로 실행/재개: API 비용 발생
.venv/bin/python -u -m experiments.evidence_pilot35 --output runs/pilot35 --run
```

저장소에는 코드·테스트·문서·개발용 사양/참조와 집계 보고서를 보관합니다. `runs/`의 후기 원문·모델 호출 캐시·개별 실행 결과, 환경변수 파일과 가상환경은 포함하지 않습니다. 로컬 코퍼스가 없어도 `examples/product_chat.py`의 합성 예제와 기본 단위 검사를 실행할 수 있습니다. 코드 라이선스는 아직 결정하지 않았습니다.

## 2026-12-15 Evidence Planning 프로토타입

기존 구현을 보존하고 `intentrag.evidence.EvidenceDiscovery`를 별도 진입점으로 추가했습니다. 구조화된 요구와 적용 대상, 상품별 여섯 근거 상태, 취득 의존성, 제한적 재조회, 예산·출처·오류 추적을 구현했습니다. 정적 목록·의존성·동적 정책을 같은 로컬 데이터와 실행기로 대조할 수 있습니다. 기본 `ProductDiscovery`는 바꾸지 않았습니다.

[감사·설계·연구·평가 문서](docs/evidence-planning/README.md) · [실제 데이터 행동 검증 결과](reports/evidence-planning-prototype.md)

```sh
.venv/bin/python -m experiments.evidence_prototype --output runs/evidence-planning-my-run
```

이 실행은 수기 계획과 기존 스냅샷으로 알고리즘 동작을 확인합니다. 모델의 자연어 해석·경험 판정 성능이나 독립 평가 결과가 아닙니다. 대규모 평가와 새로운 데이터 전송은 실행하지 않았습니다.

## 상품 탐색 개편 구현

공식 사양을 직접 비교하고 경험 후기를 목적별로 조회하는 공개 진입점은 `from intentrag import ProductDiscovery`다. 필수 조건과 선호를 구분하고, 선호의 확인 질문과 검증된 추천을 함께 반환한다. [소스 기준과 실행 방법](docs/source-baseline.md)에 입력·응답 계약과 검증 범위를 정리했다.

## 설치와 첫 실행

Python 3.11 이상에서 저장소 루트의 소스를 설치합니다.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python examples/product_chat.py
```

예제는 합성 후기 2건과 고정 계획을 사용합니다. API 키와 연구 데이터 없이 실행할 수 있습니다.

## 채팅 앱에 연결

```python
from intentrag import IntentRAG, ReviewIndex

index = ReviewIndex(catalog, reviews)
engine = IntentRAG(index=index, complete=planner)
result = engine.query(user_message)

print(result.metadata["status"])
for source in result.source_nodes:
    print(source.node.node_id, source.node.metadata, source.node.text)
```

- `catalog`는 모델 ID별 사양 사전이고, `reviews`는 모델 ID·후기 ID·행 번호·후기 원문을 가진 레코드입니다.
- `planner(prompt)`는 호출자가 선택한 모델에서 **검색 계획 JSON 문자열**을 반환합니다.
- 결과 상태는 `executed`, `clarify`, `invalid`입니다. 검색을 실행하면 후기 원문과 출처 노드를 반환합니다.

채팅 앱에서 대화 상태, 확인 질문, 추천 문장 생성을 담당합니다. 현재 엔진은 턴마다 검색 계획을 만들고 후기 근거를 조회합니다. 입력 필드, 계획 예시, 추천 문장에 출처를 연결하는 방법은 [채팅 연동 가이드](docs/chat-integration.md)에 있습니다.

## 개발과 평가

```sh
uv sync --locked
uv run --locked python -m unittest discover
uv run --locked python -m unittest discover -s archive/tests
```

고정 회귀 120문항에서 목적별 조건을 적용한 실행과 필요한 출처만 조회하는 순차 기준선은 같은 자동 계획으로 각각 **94/120** 문항에 공동 성공했습니다. 신규 합성 8문항에서 순차 실행의 선행 상품 ID 전달을 차단하자 공동 성공이 **5/8에서 2/8**로 줄었습니다. 사용자 과제 결과는 수집 전입니다.

- [개발 과정과 설계 결정](docs/development.md)
- [공개 배포 준비와 패키지 빌드](docs/release.md)
- [연구 결과](reports/research-results.md) · [실험 재현](reports/evaluation-run.md) · [이전 실험](archive/README.md)

## 라이선스

코드 라이선스는 결정 대기 중입니다.
