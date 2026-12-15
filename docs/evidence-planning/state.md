# Evidence State Specification

## 문제·선택 이유

문서 목록만 있으면 ‘아직 안 찾음’과 ‘찾았지만 부족함’, ‘반증 있음’이 구분되지 않는다. 대안은 기존 3상태 표, 하나의 전역 confidence, 상품×요구별 누적 상태다. 마지막을 선택했다. 같은 문서도 여러 요구 cell에서 별도로 평가하고 출처 관계를 보존한다.

`cells[product_id][requirement_id] = Cell(status, observations, attempts, seen, reasons, errors)`다. **blocked는 상태가 아니라 dependency_ready의 실행 준비 조건**이다. 후보 제외도 cell을 지우는 대신 정책이 상태를 읽어 결정한다.

| 상태 | 정확한 의미 | 추천에 미치는 영향 |
| --- | --- | --- |
| UNRESOLVED | 아직 취득/판정하지 않음. 예산 소진 시 그대로 보존 | 필수면 확정 불가 |
| SUPPORTED | 현재 받아들인 지지 observation이 있고 반대가 없음 | 적용 필수 조건을 충족했다고 판단 가능 |
| CONTRADICTED | 반대 observation이 있고 지지가 없음 | 필수 조건이면 최종 추천 제외 |
| INSUFFICIENT | 조회했지만 받아들인 지지·반증 observation이 없음 | 부족 대안/보류, 부적격으로 간주하지 않음 |
| CONFLICTING | 지지·반증이 공존하거나 공식 값 자체가 불일치 | 필수면 보류, 제한적 검증 가능 |
| NOT_APPLICABLE | 명시 대상 범위 밖이거나 조건부 적용의 전제가 반증됨 | 해당 cell은 적격 판단에서 제외 |

## 근거 계약

Passage는 source_id, product, entity_kind, source_type, text, value, provenance를 가진다. 로컬 사양은 URL·retrieved_on·verification을 provenance에 남기고, 후기는 model·line·corpus를 남긴다. 이 필드는 원자료의 출처이며 이번 실행이 최신 웹 사실을 다시 검증했다는 뜻은 아니다.

Finding은 source_id, 정확한 quote, polarity=support/contradict, confidence, reason, context다. Observation은 Passage와 Finding을 묶는다. 상품·구성 요소·출처 종류는 검색 포트 응답과 대상 행동을 대조한다. 의미 판정은 실제 제공 구절의 출처·인용 존재·context 필드 정합성을 추가 검사한다. 모델이 context를 복사했다는 사실은 실제 환경 함의의 정답을 보장하지 않는다.

공식 confidence=1은 **저장값 비교가 결정론적**이라는 표식이다. 소스 자체가 절대 참일 확률이 아니다. 경험 confidence는 모델이 제출한 미보정 값이며 순위나 정보 이득 확률에 사용하지 않는다. 사람 근거 주석으로 신뢰도를 보정한 것은 아니다.

## 상태 전이

초기는 범위 안 UNRESOLVED, 밖 NOT_APPLICABLE이다. 조회 결과가 비면 INSUFFICIENT다. 기존 observation은 지우지 않는다. 새로운 결과를 합쳐 지지만 있으면 SUPPORTED, 반증만 있으면 CONTRADICTED, 둘 다 있으면 CONFLICTING이다. 같은 공식 조건의 서로 다른 값은 모두 임계치를 통과하더라도 CONFLICTING이다. 같은 source/quote/polarity는 중복 누적하지 않는다.

```mermaid
stateDiagram-v2
    [*] --> UNRESOLVED
    UNRESOLVED --> INSUFFICIENT: 관측 없음
    UNRESOLVED --> SUPPORTED: 지지
    UNRESOLVED --> CONTRADICTED: 반증
    INSUFFICIENT --> SUPPORTED: 추가 지지
    INSUFFICIENT --> CONTRADICTED: 추가 반증
    SUPPORTED --> CONFLICTING: 반증 추가
    CONTRADICTED --> CONFLICTING: 지지 추가
    CONFLICTING --> CONFLICTING: 누적 근거 보존
```

NOT_APPLICABLE은 별도의 적용 범위 판정이다. `after`의 선행 요구가 부족하다고 후속을 NOT_APPLICABLE로 바꾸지 않는다. `if_supported`의 전제가 부족/충돌이면 후속은 blocked로 남고, 전제가 반증/적용 제외이면 후속을 NOT_APPLICABLE로 전파한다.

오류는 근거 극성이 아니다. retrieval_failure는 포트 실패·대상/출처 위반이고 inference_failure는 JSON/스키마·인용·판정 실패다. 오류가 나도 기존 근거를 보존한다. 최초 오류 cell만 INSUFFICIENT로 바꾼다. 모델 예산 부족은 errors가 아닌 reason과 stop_reason에 남긴다.

## 경험 근거의 한계와 검증

SUPPORTED는 회수한 자료에서 요구에 맞는 경험 보고를 확인했다는 뜻이다. 개인에게 같은 결과를 보장하지 않는다. 응답은 experience_caveat를 포함하고, 상반된 보고를 투표로 지우지 않는다. 후기 수로 대표성·인구 비율·제품 전체 품질을 추정하지 않는다. 첫 지지 후 종료하므로 미회수 반례가 있을 수 있다. 동일 사용자 중복·시점·펌웨어·환경 차이의 자동 정규화와 충돌 해소는 미구현이다. 따라서 충돌 상태를 새 긍정 한 건으로 SUPPORTED에 되돌리지 않는다. 현재 공식 스냅샷은 한 번에 가능한 모든 해당 출처를 반환하며 충돌을 발견해도 새 자료를 자동 수집하지 않는다.

검증은 누락≠반증, 서로 다른 값/극성 누적, 조건부 범위 전파, 인용 조작 거부, 오류 분류 단위 검사다. 충분한 근거의 의미적 정답·경험 충돌 처리의 적절성은 독립 사람 평가로 남긴다.
