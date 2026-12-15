# Retrieval Policy Specification

## 문제·대안·선택

어떤 검색이 현재 구매 결정을 바꿀 수 있는지 설명할 필요가 있다. 고려한 대안은 고정 순서, 필수 우선, 최저 비용, 후보 제거 확률, uncertainty 우선, DAG 순서, 정보 이득, 학습 정책이다. 초기에는 **필수성·미해결/충돌·후속 준비 기여·비용·시도 횟수**를 이용한 계산 가능한 휴리스틱을 선택했다. 확률을 보정할 데이터가 없으므로 기대 정보 이득 또는 최적 정책이라고 부르지 않는다.

## 행동과 선택 식

Action은 product, requirement, target_entity, source, query, prerequisite, attempt, limit, estimated_cost, expected_utility, purpose를 가진다. source는 official/review, purpose는 resolve/fill_gap/check_conflict다. 새 후보 검색·실행 도중 LLM 질의 생성은 미구현이다. 후보는 기존 고정 카탈로그 전체다.

실행 가능한 cell에 대해 다음을 계산한다.

\[
u(a)=\frac{w(r)\,g(s)+d(r)}{1+t(r,p)},\qquad score(a)=\frac{u(a)}{c(a)}
\]

| 항 | 구현 값 | 해석 |
| --- | --- | --- |
| w | must=4, verify=2, prefer=1 | 필수 판단 우선이라는 설계 가정 |
| g | CONFLICTING=1.5, 그 외=1 | 충돌의 검증 가중치 |
| d | 이 요구를 참조하는 직접 후속 요구 개수 | 선행 조회가 준비시킬 수 있는 행동의 수 |
| t | 상품×요구의 이미 사용한 시도 횟수 | 반복 감쇠 |
| c | official=1, review=3 | 상대 비용 가정. 실측 시간·가격 아님 |

가장 큰 score를 선택하고 동점은 attempt, requirement ID, product ID 순으로 정한다. 선택지와 점수도 trace에 남긴다. 가중치는 개발용 초기 정책이며 사람 합의된 보편 기준이나 측정한 후보 제거 확률이 아니다. 연구 평가 전에 개발셋에서 고정하고 sensitivity를 별도로 보고한다. 학습·calibration이 없으므로 expected_utility라는 필드명도 **heuristic proxy**를 뜻한다.

## 실행 가능성과 후보 제거

범위 밖 cell과 선행 조건 미준비 cell은 실행하지 않는다. 공식 조회는 스냅샷의 같은 attribute/condition 출처를 한 차례 모으므로 반복하지 않는다. source가 문서 한도보다 많으면 일부만 보고 확신하는 대신 포트 오류로 남긴다.

일반적인 `after`는 선행 요구의 최초 판정 후 준비된다. 부족도 ‘판정 시도 완료’이므로 순서 의존만 풀린다. `if_supported`는 지지 상태에서만 후속 조회가 준비된다. structured 모드는 after를 무시하지만 if_supported의 원래 조건부 의미는 유지한다.

공식 필수 CONTRADICTED는 그 goal의 후보를 안전하게 제거하고 후속 비용을 쓰지 않는다. INSUFFICIENT/CONFLICTING은 제거 근거가 아니다. 경험의 반증만 나온 경우도 반대 개인 경험을 추가 발견할 수 있어 조기 pruning하지 않는다. 추가 검색 후 상태가 바뀔 수 있다. 최종 결정 시 경험 필수 CONTRADICTED는 추천에서 제외한다.

## 반복과 종료

adaptive는 INSUFFICIENT, CONFLICTING, 경험 CONTRADICTED의 추가 시도를 허용한다. 같은 cell의 이미 본 source ID를 제외하고, 미리 제공된 alternate_search가 있으면 두 번째부터 사용한다. 없으면 같은 질의의 다음 미조회 문서를 찾는다. `attempts_per_cell` 기본 2, 허용 범위 1–4다. SUPPORTED는 추가 조회하지 않으므로 미회수 반례 가능성이 있다.

종료는 준비된 유용 행동 없음, 모든 cell 해소, 요청 deadline, 검색 호출/문서 한도, 모델 호출/토큰 한도, 필수 모호함 확인 요청이다. 불필요한 재해석·무한 반복은 없다. 최대 검색 행동 수는 min(호출 한도, 상품 수×요구 수×cell 시도 한도)다. 경험 판정 실패도 시도를 소비한다.

Budget 기본은 검색 12회, 문서 36건, 행동당 3건, LLM 0회/0토큰, 10초다. LLM을 사용하려면 명시 호출·토큰 예산이 필요하다. 해석과 의미 판정은 같은 Meter를 쓴다. 입력 token_count+출력 cap을 호출 전에 예약하고 검증된 실사용만 환급한다. 오류 시 예약 비용을 유지한다. 포트 내부의 숨은 재시도는 금지다. 토큰 계수기는 모델 chat framing까지 포함하는 상한을 제공해야 한다.

시각은 monotonic으로 측정하고 남은 시간을 포트 timeout으로 넘긴다. Python 동기 호출을 강제 선점하지 않으므로 포트가 timeout을 지키지 않으면 hard wall-clock SLA를 보장할 수 없다. Snapshot BM25도 연산 도중 취소하지 않는다. 다음 행동은 deadline 이후 시작하지 않는다. 실서비스에는 취소 가능한 I/O 어댑터가 필요하다.

## 병렬성·한계·검증

동시에 준비된 서로 다른 product×requirement cell은 의존성 측면에서 병렬 실행할 수 있다. 현재 구현은 정책 분석과 예산 일관성을 위해 한 번에 하나만 선택한다. 병렬화를 넣으려면 공유 예산 원자 예약과 상태 갱신 순서 검증이 필요하다. 단순한 요청도 카탈로그 전체 조회가 필요한 수만큼의 행동을 사용한다. cell별 공식 조회는 이전 batch보다 호출 수가 많을 수 있다. 이번 구현에서 retrieval call은 포트 호출이며 실제 HTTP 요청 수와 같지 않다.

실측 행동 비교·예산/오류 테스트로 정책 동작을 검증한다. 추후 동일 예산의 정적 계획·저비용 순서·round-robin·Adaptive-k/분해 기준선보다 이득이 없다면 휴리스틱 또는 적응 구조를 단순화한다.
