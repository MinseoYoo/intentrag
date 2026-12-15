# Intent Representation Specification

## 문제·대안·선택

자연어를 키워드로만 나누면 어떤 상품·구성 요소·목적에 조건을 적용하는지 잃을 수 있다. 대안은 자유형 하위 질의, 전역 attribute–value 목록, 그래프, typed list다. 선택은 **typed list + 명시 ID 관계**다. 관계는 조회 준비 여부와 조건부 적용에만 사용한다. 도메인 계약은 `intentrag/evidence/domain.py`에 있으며 LLM·파일·검색 엔진을 import하지 않는다.

## 데이터 계약

| 객체 | 주요 필드 | 의미 |
| --- | --- | --- |
| Intent | query, goals, entities, requirements, clarification/role | 독립 요청 원문과 해석 |
| Goal | id, purpose, products, rank_by, descending | 한 첫 화면 응답 섹션의 구매 목적; products=[]는 전체 고정 카탈로그 |
| Entity | id, kind, products | 적용 대상; kind=product/earbuds/case, 상품 집합은 canonical ID |
| Requirement | id, goal, entity, span, meaning | 요구–목적–대상 연결과 원문 근거 |
| 역할·해석 | role=must/prefer/verify, origin=explicit/inferred, uncertainty | 필수 조건·상대 선호·정보 확인 및 해석 불확실성 |
| Context | context | 사용 환경·기기 조합·활동·개인차를 해석한 텍스트; 검색 키와 분리 |
| Evidence Requirement | evidence_type=official/experience, attribute/operator/value, search/alternate_search | 사양 직접 판정 또는 경험 검색에 필요한 근거 유형 |
| 값 선택 | selection, operating_condition | 공시 최댓값과 특정 운영 모드 구분. 최장 순위는 Goal.rank_by로 분리 |
| Dependency | requirement, relation=after/if_supported | 취득 선행 관계 또는 명시 조건부 적용 |

Constraint와 Preference는 별도 중복 객체 대신 Requirement.role의 must와 prefer로 표현한다. Context와 Uncertainty도 불필요한 wrapper 없이 명시 필드로 유지한다.

## 검증 규칙

요구 ID는 요청 전체에서 유일하다. 모든 goal/entity/dependency 참조가 존재해야 한다. 모든 goal은 근거 요구를 가진다. 원문 span이 query에 실제 포함되어야 한다. 같은 goal 내부의 DAG만 허용하고 self-edge·cycle·중복 의존성은 거부한다. 상품 범위 ID는 실행 시 고정 카탈로그와 대조한다.

`must + inferred` 또는 불확실성이 남은 must는 거부한다. 필수 의미가 애매하면 clarification_role=must로 응답을 보류해야 한다. 추정·선호의 모호함만 있으면 명확한 필수 조건과 함께 진행하고 follow_up에 남긴다. 원문 span의 존재는 의미적 해석의 정답을 보장하지 않는다.

수치 ge/le는 음수가 아닌 유한 숫자다. bool과 수치는 별개다. 공식 eq는 타입이 맞는 값만 비교한다. `known`은 순위용 값 확보에 쓰며 최장 요청에 임의 임계치를 만들지 않는다. 특정 모드라면 운영 조건을 명시한다. 적절한 단위 정규화는 어댑터 계약이며 현재 시간 속성은 저장된 hour 단위다.

## 예시

“두 기기 동시 연결이 필수야. 착용감은 편하면 좋겠어.”는 같은 goal에 공식 multipoint must와 experience comfort prefer를 둔다. comfort의 `after: multipoint`는 공식 확인 뒤 후기 검색을 시작하도록 한다. `if_supported`는 “멀티포인트 제품에 한해서 연결 안정성도 비교해 줘” 같은 **조건부 적용**에만 사용한다. 일반 AND 조건을 if_supported로 바꾸면 미확인/탈락 의미가 바뀌므로 금지한다.

‘케이스 방수’는 Entity.kind=case다. 기존 데이터의 product 수준 방수 값으로 답하지 않는다. 어댑터가 case 귀속 근거를 제공하지 못하면 INSUFFICIENT다. 실제 후기의 earbud/case 귀속을 추정하는 자동 어댑터는 아직 없다.

## 한계·검증

AND 요구와 명시 조건부 범위만 지원한다. OR, 묶음 상품, 상대 상품 대비 수치, 사용 조건의 논리식, 부모 답으로 새 상품 ID를 생성하는 템플릿은 아직 없다. 이런 요청을 임의 AND로 변환하면 안 된다. 제품 목적을 크게 변경하지 않고 확장할 수 있으나 새 계약·정답 검증이 먼저 필요하다. 단위 검사는 ID·cycle·원문·불확실 must·범위를, P4 사람 주석은 목적·역할·환경·scope의 의미 정확도를 검증한다.
