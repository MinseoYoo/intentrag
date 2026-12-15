# 상품 탐색 소스 기준

2026년 12월 14일. 상품명 없는 단일 구매 요청의 첫 추천을 위한 연구 프로토타입 기준이다.

## 공개 진입점

```python
from pathlib import Path
from intentrag import ProductDiscovery

# complete(prompt)는 모델이 생성한 JSON 문자열을 반환한다.
engine = ProductDiscovery(
    root=Path("/Users/myoo/Desktop/myoo-dev/intentrag_legacy"),
    complete=complete,
    review_budget=12,
)
result = engine.run("두 기기 동시 연결은 필수야. 자동 전환도 되면 좋겠어.")
print(result["answers"])
```

root는 카탈로그와 리뷰 스냅샷 경로다. 패키지 배포와 별도로 해당 데이터가 있어야 실행할 수 있다. 기존 IntentRAG와 ReviewIndex 공개 진입점 및 RevisedDiscovery 이름을 지원한다.

## 소스의 책임

| 파일 | 책임 |
| --- | --- |
| intentrag/revised/contracts.py | 구매 목적·필수·선호, 실행 조건, 경험 판정, 질문의 역할 |
| intentrag/revised/catalog.py | 공식 사양 조회, 수치와 최댓값 비교, 운영 조건과 출처 유지 |
| intentrag/revised/workflow.py | 해석·조회·판정표·추천·대안·확인 질문의 실행 |
| intentrag/discovery.py | 기존 비교 구현과 JSON 호출·검색·그래프 연결의 공통 기반 |
| experiments/revised_comparison.py | 기존 문항·채점 함수에 의한 이전 구현과 개편 구현 비교 |

공식 속성의 충족·위반·미확인을 판단하고 필수 조건을 통과한 후보를 유지한다. 사양이 없는 경우 해당 항목을 미확인으로 표시한다. 복수 출처가 충돌하는 경우도 미확인으로 둔다. 최대 통화 시간을 비교할 때 다른 후보 값이 없으면 최고값을 확정하지 않는다.

사용 설명 condition과 사양 키 operating_condition을 별도로 유지한다. 지정 운영 조건이 있으면 그 값으로 비교한다. 일반 통화 시간 요청은 기존 파일럿에서 합의한 최대 공시값 기준으로 비교한다.

## 확인 질문과 부분 완수

clarification_role=must인 질문은 구매 판단에 필요한 필수 요구가 모호한 경우다. 응답은 clarify이고 추천을 보류한다. 기존 계획의 질문에 역할 정보가 없으면 이 동작을 기본으로 적용한다.

clarification_role=prefer인 질문은 선택적 선호를 확인하는 경우다. 파악한 요구로 조회와 판정을 진행하고, 필수 조건이 확인된 상품을 먼저 제시한다. follow_up에 질문을 담고 unverified_preferences에 확인되지 않은 선호를 상품별로 기록한다. 선호 미확인 상태를 충족으로 바꾸지 않는다. 필수 조건이 미확인이면 확정 추천에서 보류하고 대안의 uncertainty에 이유를 남긴다.

## 검증과 소스 확정의 범위

45개 테스트가 통과했다. 이번 추가 검사는 선호 질문이 필수 조건 충족 추천을 막지 않는지, 필수 질문은 추천을 보류하는지, 기존 질문 기본값과 공개 진입점 입력 검증이다. 의존성 잠금 일치와 wheel 패키지 내 revised 모듈 포함을 확인했다.

이전 실제 모델 실행의 점수는 개편 구현 15/16, 새 기준선 15/16이다. 이번 질문 정책 변경의 새 모델 실행은 P01의 DNS 오류로 막혀 점수가 생성되지 않았다. 테스트의 통과를 새 모델 성능으로 해석할 수 없다. 동일한 입력·정답·채점기로 다음 명령을 실행할 수 있다.

```sh
.venv/bin/python -m experiments.revised_comparison --fresh-baseline --output runs/revised-final-initial16
```

현재 코드는 모델의 경험 판정과 질문 역할 분류에 의존한다. 인용문 존재와 상품 매핑은 검증하지만 의미적 함의의 정확성은 사람 평가가 필요하다. 자연어 다듬기, 제한적 재조회 및 HTTP 서비스는 이후 구현 범위다. LangGraph 그래프 호출은 선택 설치 환경에서 사용할 수 있으며 이번 검증은 Python 기본 경로에 해당한다.

[source-baseline.json](source-baseline.json)은 기준 소스·설정의 해시와 검증 결과를 기록한다.

## 값 선택·조건·순위 분리 업데이트

통화 시간의 selection은 published_max 또는 specific_mode로 값의 선택 방식을 지정한다. operator는 eq/ge/le로 조건을 비교하며, 최장·최단 요청은 Goal.ranking의 direction으로 표현한다. 순위 계산은 필수 조건을 충족한 후보에만 적용한다. 예전 operator=max 또는 operating_condition=maximum 계획은 새 계약에서 거부한다. 기존 모델 호출과 자료는 이전 결과로 보존하고 새 실행은 새로운 output 폴더에 기록한다.

기존 문항과 평가 채점기를 사용한다. 총 52개 테스트가 통과했다. [이번 소스 해시](source-baseline-v2.json)에 새 계약의 기준을 기록했다. 실제 모델 점수는 새 실행에서 확인해야 한다.
