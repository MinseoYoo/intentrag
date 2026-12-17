# ProductDiscovery 아키텍처

공개 진입점 `intentrag.ProductDiscovery`는 `intentrag.workflow`에 정의되어 있습니다. LLM·검색 프레임워크를 상속하지 않는 고정 워크플로우입니다.

```mermaid
flowchart TD
    Q["고객의 자연어 요청"] --> I["LLM 해석 · PurchasePlan 검증"]
    I --> C{"필수 의미가 모호한가?"}
    C -->|예| Ask["clarify · 확인 질문"]
    C -->|아니오| Filter["Catalog.judge · 공식 조건 판정"]
    Facts[("제품 목록 및 공식 사양")] --> Filter
    Filter --> Table["상품별 조건 판정표"]
    Filter -->|경험 조건이 있는 후보| Search["조건별 BM25 검색"]
    Reviews[("상품 후기")] --> Search
    Search --> Judge["LLM 경험 판정"]
    Judge --> Verify["상품 ID · 출처 · 인용 검증"]
    Verify --> Table
    Table --> Rank["필수 조건 확인 및 선호 순위 계산"]
    Rank --> Ready["ready · 최대 두 상품과 근거"]
    Rank --> Missing["insufficient_evidence · 근거 부족"]
    Rank --> NoneFound["no_match · 조건 미충족"]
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

현재 구조는 상품별 고정 판정표이며 검색-판정 반복 루프, 적응형 검색, 대화형 개인화를 구현하지 않습니다. 사양은 고정 스냅샷입니다. Criterion.component와 공식 사양 레코드의 component가 일치해야 해당 사양을 사용합니다. 기존 Sony 사양 레코드의 기본값은 earbuds이며 케이스 사양은 charging_case로 명시합니다. `runs/`의 원본과 이전 실험 구현은 현재 패키지의 구성 요소가 아닙니다.

요청이 명확하지만 현재 계약과 출처로 검증할 수 없는 조건은 `unsupported`로 기록한다. 원문 구간과 필수·선호 역할을 보존하고 상품별 판정을 미확인으로 둔다. 필수이면 확정 추천을 제한하고, 선호이면 확인된 필수 조건을 충족한 상품은 추천할 수 있다.


## 실제 구매 로그 평가 구조

[구매 평가 코드](../experiments/purchase/README.md)는 당시 노출된 후보의 제목을 순위화한다. 아래 라우터는 저장된 결과를 재생하는 실험용 코드다.

```mermaid
flowchart TD
    Logs[("KuaiSearch-Lite")] --> Build["build.py · 세션 선별과 후보 순서 섞기"]
    Build --> Inputs["원문 쿼리와 노출 상품 제목"]
    Build --> Labels["구매 상품 ID"]
    Inputs --> A["A · 원문 BM25"]
    Inputs --> B["B · 일반 재작성 BM25"]
    Inputs --> C["C · 조건별 재작성 BM25"]
    B -->|상위 5개| D["D · LLM 추천"]
    C -->|상위 5개| E["E · LLM 추천"]
    C -->|상위 5개와 조건별 검색어| F["F · 조건 전달 추천"]
    A & B & C & D & E & F --> Results["전략별 선택 상품 최대 2개"]
    Inputs -->|원문만| Router["router.py · 복잡도에 따라 A, B, F 선택"]
    Results --> Replay["전략별 및 라우터 결과 채점"]
    Router --> Replay
    Labels --> Replay
```
