# IntentRAG

브랜드 공식몰에서 상품명이 없는 자연어 구매 요청을 받아, 상품과 근거를 첫 응답에 제공하는 연구용 Python 라이브러리입니다. 현재 메인 경로는 `ProductDiscovery` 하나입니다.

## 연구 결과

상품명을 모르는 고객의 요청을 조건별로 나누면 첫 추천이 더 정확해지는지 검증했습니다. **복합 요청에서 근거를 더 많이 찾았지만, 첫 추천의 일관된 개선은 확인하지 못했습니다.** 1차 연구를 마치고 검증 코드와 결과를 공개합니다.

| 평가 | 결과 |
|---|---|
| 복합 후기 검색 | 조건별 검색 4/12, 일반 재작성 2/12 |
| Sony 첫 응답 | 43문항에서 두 방식의 답변이 각각 동일 |
| 구매 로그에서 최대 두 상품 선택 | 일반 재작성 BM25 22/87, 구매 조건을 전달한 LLM 추천 21/87, 복잡도 라우터 22/87 |

[연구 보고서와 재개 조건](docs/reports/findings.md) · [아키텍처 구조도](docs/architecture.md) · [구매 로그 실험 재현](experiments/purchase/README.md)

## 처리 흐름

1. LLM이 구매 목적, 필수 조건, 선호와 경험 검색어를 `PurchasePlan`으로 구조화합니다.
2. `Catalog`가 공식 사양을 비교하고 필수 조건이 확인된 후보를 추립니다.
3. BM25가 경험 요구별 후기를 검색하고 LLM이 상품별 충족 여부를 판단합니다.
4. 코드가 상품 귀속·원문 인용을 검사하고, 필수 적격 후보 안에서 순서를 정해 최대 2개를 추천합니다.

검색 결과에 따른 재조회나 계획 수정은 수행하지 않습니다. 입력의 필수 의미가 모호하면 확인을 요청하며, 근거 부족은 불충족과 구분합니다. 공식 사양은 이어폰 본체와 충전 케이스를 구분합니다. 케이스 등급 자료가 없으면 미확인으로 처리합니다. [코드 구조와 계약](docs/architecture.md)을 참고하세요.

## 설치와 합성 예제

Python 3.11 이상이 필요합니다. 런타임 직접 의존성은 Pydantic입니다.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m examples.product_chat
python -m unittest discover
```

예제와 테스트는 합성 후기·고정 모델 응답으로 실행되며 API 키와 외부 후기 코퍼스가 필요하지 않습니다.

## 사용

```python
from pathlib import Path
from intentrag import ProductDiscovery

# complete(prompt)는 호출자가 선택한 모델의 JSON 응답 문자열을 반환합니다.
engine = ProductDiscovery(Path("/path/to/project-data"), complete, review_budget=12)
result = engine.run("공식 최대 통화 5시간 이상이고 오래 착용해도 편하면 좋겠어.")
for answer in result["answers"]:
    print(answer["status"], answer["recommendations"])
```

호출자가 제공할 데이터 루트의 파일은 다음과 같습니다.

| 경로 | 필수 레코드 필드 |
|---|---|
| `data/prototype-v1/products.jsonl` | `product_id`, `model`, 선택적 `model_code` |
| `data/prototype-v1/official_facts.jsonl` | `product_id`, `source_id`, `facts` |
| `runs/full/reviews.jsonl` | `model`, `rid`, `text` |

저장소의 사양 스냅샷은 Sony 3종 개발 자료입니다. 실제 후기 원문, API 키, 모델 호출 캐시와 가상환경은 Git에 포함하지 않습니다. 가격·재고·판매 가능 여부를 제공하지 않으며 운영 추천 품질을 검증한 제품이 아닙니다.

## 현재 코드

| 위치 | 역할 |
|---|---|
| `intentrag/workflow.py` | 데이터 로딩, 모델 호출, 해석·검색·추천 |
| `intentrag/contracts.py` | 계획·조건·경험 판정의 Pydantic 계약 |
| `intentrag/catalog.py` | 공식 사양 조회·비교·정렬 |
| `intentrag/search.py` | BM25 후기 검색 |
| `tests/` | 메인 경로의 격리된 단위 검사 |
| `examples/product_chat.py` | 합성 데이터 전체 실행 예제 |

## 평가

[실제 검색어와 구매 상품 기반 평가](experiments/purchase/README.md)는 KuaiSearch-Lite에서 일반 재작성과 조건별 검색의 구매 상품 적중률을 비교합니다.

[다상품군 합성 예제](experiments/multicategory/README.md)는 네 상품군의 실행과 채점 형식을 점검합니다.

| 평가 | 실행 및 해석 |
|---|---|
| [Sony 첫 응답 회귀 5문항](experiments/golden_v1/README.md) | 저장된 응답을 재채점합니다. API 키와 후기 원문 없이 실행할 수 있습니다. |
| [Sony 구매 상황 43문항](experiments/golden_v2/README.md) | 동일한 자료에서 변경 전후의 추천, 근거 부족, 필수 조건 위반을 비교합니다. |
| [이어폰 후기 검색 162문항](experiments/evidence_retrieval/earbuds_v1/README.md) | Amazon Reviews 2023에서 제한된 검색 예산으로 같은 상품의 필수 근거를 찾는지 평가합니다. |

```sh
python experiments/golden_v1/evaluate.py
```

실제 모델을 호출하는 평가에는 별도 설정과 코퍼스가 필요합니다. 사용한 모델, 데이터 출처, 기준선과 비교하는 방법은 각 평가의 설명서를 참고하세요.

## 기여

로컬에서 위 설치 명령을 실행한 뒤 변경 사항과 관련된 테스트를 추가하고 `python -m unittest discover`로 확인합니다. 동결된 평가의 라벨과 채점 기준을 바꿀 때는 새 버전에서 변경 전후를 함께 채점합니다. PR에는 해결한 구매 상황과 재현 명령을 포함해 주세요.

## 라이선스

코드 라이선스는 미정입니다. 외부 데이터와 제조사 자료의 출처는 각 데이터 설명서에 기록합니다.
