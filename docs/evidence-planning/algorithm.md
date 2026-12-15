# Core Algorithm Specification

## 문제와 선택

구매 요구에 필요한 정보를 순서와 예산이 있는 취득 행동으로 바꾼다. 고려한 대안은 고정 분해 실행, 모델이 전체 루프를 통제하는 ReAct, 별도 DAG 실행 프레임워크다. 초기 선택은 일반 Python의 상태 기계다. `select_action`, `update_cell`, 종료·적격 정책을 LLM 밖에 두어 행동 효과를 추적한다.

## 입력·출력·내부 상태

입력은 자연어 `query`와 명시적인 ModelPort, 또는 검증된 `Intent`다. 두 경로는 각각 `EvidenceDiscovery.run`과 `run_plan`이다. 공통 입력은 RetrievalPort와 Budget, mode다. 모델·검색 엔진은 생성자 주입으로 교체한다. `SnapshotRetrieval.from_root(root)`가 기존 Sony 상품/사양/4,726개 후기를 연결한다.

출력은 interpretation, answers, evidence_state, trace, usage, stop_reason, mode/model이다. answer는 goal별 ready/insufficient_evidence/no_match/clarify, 최대 2개 추천, 미확인 대안, 제외 상품, 미확인 선호, 출처를 포함한다. 문장 생성 없이 구조화된 응답을 반환하며 근거 원문은 state에 남긴다.

내부 상태는 상품×요구 Cell, 고정 Intent, 시도/이미 본 출처 집합, 검색·모델 예산 Meter, 행동 trace다. 모델이 검색 중 원래 필수 조건을 몰래 수정하지 못한다.

## 실행 절차

```python
intent = validate_or_interpret(query)  # 모델 사용 시 호출·토큰 예약
cells = initialize_all_catalog_products(intent)
while True:
    propagate_conditional_scope(cells)  # 도달하지 못한 선행 결과는 그대로 보류
    actions = enumerate_ready_cells(intent, cells)
    if not actions or budget_exhausted():
        break
    action = choose_max_heuristic_utility_per_cost(actions)
    reserve_retrieval_attempt_and_document_limit(action)
    passages = retrieve(action, exclude=cell.seen, timeout=remaining_time)
    validate_product_component_source(passages)
    observations = compare_official_values_or_judge_experience(passages)
    validate_quotes_and_context(observations)
    accumulate_without_erasing_counterevidence(cell, observations)
    trace(action, choices, old_state, new_state, errors)
return decide_hard_feasibility_then_preferences(cells)
```

실제 구현은 검색과 의미 추론의 실패를 다른 경로에 기록하고, model_budget이면 루프를 종료한다. 모드별 선택 차이는 [정책](policy.md)에 명시한다. 이 알고리즘의 계산은 단순하며 현재 최대 후보 3×요구 24개의 표를 다룬다. 매 반복 전체 준비 행동을 열거하므로 큰 카탈로그에 그대로 쓰기에 적합하지 않다.

```mermaid
flowchart TD
    I["원문 → 검증된 Intent"] --> S["상품×요구 상태 초기화"]
    S --> P["준비 행동 열거·예산 확인"]
    P --> B{"실행 가능한 행동?"}
    B -->|아니오| D["필수 적격·선호 순위·부족 응답"]
    B -->|예| A["점수로 행동 선택"]
    A --> R["포트 조회·대상과 출처 검사"]
    R --> E["사양 비교 또는 경험 의미 판정"]
    E --> U["근거 누적·상태 전이·trace"]
    U --> P
```

## 네 가지 결정 책임

1. **필수 적격:** 적용 must가 모두 SUPPORTED 또는 적절히 NOT_APPLICABLE이어야 한다. CONTRADICTED는 제외, 부족·충돌·미조회는 확정 추천에서 보류한다.
2. **선호 적합:** 적격 후보에 대해 지지된 prefer 수로 정렬한다. 동점은 상품 ID다. 가중 trade-off를 모델이 암묵적으로 결정하지 않는다.
3. **근거 충분성:** 최소 하나의 적용 근거가 있어야 한다. 순수 경험 목적은 그 경험의 지지 없이 사양으로 대체 충족하지 않는다. 공식 필수는 확인했지만 경험 선호만 미확인이면 선호 미확인을 붙여 추천할 수 있다.
4. **최종 응답:** 필수 충족과 근거 확보를 통과한 후보 내부에서만 순위화하고 2개까지 보여 준다. 공식 rank_by는 알려진 값 순으로 정렬하고 값 누락 후보가 있으면 ranking_complete=false다. 모든 대상이 필수 반증으로 제외됐을 때만 no_match다.

## 기존 방법과의 차이와 중복

| 비교 | 작동상 차이 | 주장하지 않는 것 |
| --- | --- | --- |
| 평면 Query Decomposition | 하위 검색문 외에 요구 역할·entity·적격·출처 상태가 다음 행동과 보류를 결정 | 모든 QD가 정적이라는 주장. Budgeted QD는 이미 적응적이다. |
| 일반 ReAct | 모델은 해석·경험 함의만 담당; 행동 열거·budget·전이·제외·중단은 코드 | ReAct보다 일반적으로 정확하거나 저렴하다는 주장 |
| Adaptive-RAG | 초기 query 복잡도 경로 선택 대신 요청 내부 cell의 관측 상태로 행동 선택 | 적응적 검색 자체의 신규성 |
| PlanRAG/Plan*RAG | 구매 조건·대상·불충족/부족/충돌을 보존하는 제한적 정책, 부모 답 템플릿 대입 없음 | 명시 계획·DAG·재계획 자체의 신규성 |
| 최근 ProductDiscovery | 최종 3상태 표에서 시도별 6상태·근거 이력·예산·선택 행동으로 확장 | 최근 구현에 상품별 상태/필수 판단이 없었다는 주장 |

## 한계·검증

의미 판정 포트가 틀리면 형식 검증만으로 함의를 고칠 수 없다. 현재 공식 필터의 조기 제거는 고정 스냅샷이 충분히 신뢰할 만하다는 가정이다. 경험 지지 후 바로 종료하므로 충돌 회수는 불완전하다. `CONFLICTING` 자동 해소나 원문 의미 재해석은 아직 없다. 부족할 때 어떤 추가 정보가 정말 도움이 되는지는 휴리스틱이다.

단위 검사에서 부족→추가 취득→지지, 경험 반증→추가 취득→충돌, 잘못된 인용, 범위, 예산을 검증한다. 실제 스냅샷 행동 대조는 구현이 다르게 실행된다는 근거다. 추천 정확도나 새 연구 기여의 근거는 [독립 평가](evaluation.md)에서만 얻는다.
