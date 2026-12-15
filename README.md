# IntentRAG

브랜드 공식몰에서 상품명이 없는 자연어 구매 요청을 받아, 상품과 근거를 첫 응답에 제공하는 연구용 Python 라이브러리입니다. 현재 메인 경로는 `ProductDiscovery`(`RevisedDiscovery`) 하나입니다.

## 처리 흐름

1. LLM이 구매 목적, 필수 조건, 선호와 경험 검색어를 `PurchasePlan`으로 구조화합니다.
2. `Catalog`가 공식 사양을 비교하고 필수 조건이 확인된 후보를 추립니다.
3. BM25가 경험 요구별 후기를 검색하고 LLM이 상품별 충족 여부를 판단합니다.
4. 코드가 상품 귀속·원문 인용을 검사하고, 필수 적격 후보 안에서 순서를 정해 최대 2개를 추천합니다.

검색 결과에 따른 재조회나 계획 수정은 수행하지 않습니다. 입력의 필수 의미가 모호하면 확인을 요청하며, 근거 부족은 불충족과 구분합니다. 현재 계약에는 케이스/이어폰 구성 요소별 scope가 없어 해당 요청을 완전히 처리하지 못합니다. [코드 구조와 계약](docs/architecture.md)을 참고하세요.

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
| `intentrag/revised/workflow.py` | 데이터 로딩, 모델 호출, 해석·검색·추천 |
| `intentrag/revised/contracts.py` | 계획·조건·경험 판정의 Pydantic 계약 |
| `intentrag/revised/catalog.py` | 공식 사양 조회·비교·정렬 |
| `intentrag/search.py` | BM25 후기 검색 |
| `tests/` | 메인 경로의 격리된 단위 검사 |
| `examples/product_chat.py` | 합성 데이터 전체 실행 예제 |

## 평가와 이전 구현

[35문항 예비 비교](reports/pilot35-results.md)와 [집계 JSON](reports/pilot35-summary.json)은 정리 전 구현의 역사적 결과입니다. 기존 경로와 Evidence Planning 경로의 Hit@2는 평가 가능한 24문항에서 각각 16/24, 10/24였습니다. 새 경로의 우위는 확인하지 못했으며 후기 정답은 LLM 임시 판정입니다. 이 PR은 기존 경로를 정리하며 추천 성능 개선을 주장하지 않습니다.

초기 `IntentRAG`/`ReviewIndex`, 일반 비교 실행기, Evidence Planning, 과거 평가 실행기·아카이브는 메인 경로에서 제거했습니다. 해당 구현과 재현 명령은 정리 전 커밋 `ece834f`에 보존돼 있습니다. 이전 API를 사용하는 호출자는 현재 `ProductDiscovery.run()` 계약으로 옮겨야 합니다.

## 라이선스

코드 라이선스는 결정 대기 중입니다.
