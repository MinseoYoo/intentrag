# ProductDiscovery 아키텍처

공개 진입점 `intentrag.ProductDiscovery`는 `intentrag.revised.RevisedDiscovery`의 별칭입니다. LLM·검색 프레임워크를 상속하지 않는 고정 워크플로우입니다.

```mermaid
flowchart TD
    A["run(query)"] --> B["interpret: PurchasePlan"]
    B --> C{"필수 해석 확인 필요?"}
    C -->|예| D["clarify"]
    C -->|아니오| E["retrieve: 공식 사양과 후기 판정"]
    E --> F["recommend: 적격성·정렬·출처"]
```

## 실행 계약

`run`은 같은 state에 `interpretation`, `sections`, `answers`를 순서대로 추가합니다. 각 메서드는 추가할 필드의 사전을 반환합니다. 요청마다 독립 실행하며 이전 대화 상태를 가정하지 않습니다.

- `interpret`는 주입한 `complete(prompt)`를 통해 `PurchasePlan`을 받습니다. Pydantic 스키마와 goal/requirement ID, 원문 span을 검증합니다.
- `retrieve`는 목적별 `table[product][criterion]`을 만듭니다. 공식 사양은 `Catalog.judge`가 수치/등급/모드를 비교하며, 공식 필수 조건 미충족·미확인 상품을 후기 후보에서 제외합니다.
- 경험 요구마다 BM25 전역 순위를 계산한 뒤 후보 상품으로 필터링하고 남은 후기 예산을 적용합니다. 반환 후기는 1,500자까지 판정 모델에 제공합니다.
- 경험 판정의 출처·상품 ID·인용문 원문 일치를 코드로 확인합니다. 이 검사는 의미적 함의를 보장하지 않습니다. 부적절한 판정은 `rejected_findings`에 남기고 미확인 상태를 유지합니다.
- `recommend`는 필수 조건이 모두 `met`인 후보를 선호 충족도와 요청된 공식 사양 순위로 정렬합니다. 일부 복수 주관적 선호의 절충에는 LLM 순서를 사용합니다. 상위 2개에 근거 출처를 연결하며 미확인 대안과 선호를 별도로 반환합니다.

상태는 `ready`, `no_match`, `insufficient_evidence`, `clarify`입니다. `no_match`와 근거 부족은 구분합니다. 모델 출력이 잘못된 경우 검증 예외를 숨기지 않습니다.

## 데이터·구현 경계

`contracts.py`는 Pydantic, `catalog.py`와 `search.py`는 표준 라이브러리만 사용합니다. `workflow.py`가 파일 로딩과 주입한 모델 함수를 연결합니다. 외부 모델·네트워크·키 읽기·재시도는 호출자의 책임입니다.

현재 구조는 상품별 고정 판정표이며 검색-판정 반복 루프, 적응형 검색, 대화형 개인화, 케이스와 이어폰의 독립 scope를 구현하지 않습니다. 사양은 고정 스냅샷입니다. `runs/`의 원본과 이전 실험 구현은 현재 패키지의 구성 요소가 아닙니다.
