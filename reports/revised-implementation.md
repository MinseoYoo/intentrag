# 쿼리 해석 아키텍처 개편 구현 및 동일 문항 비교 준비

2026년 12월 14일

## 구현

intentrag.revised에 실행 가능한 구매 조건 계약, 공식 사양 조회·비교, 경험 근거 판정과 추천 상태 구성을 추가했다. 기존 discovery.py와 기존 테스트 채점 함수는 유지했다.

- 원문을 criterion의 attribute·operator·value·unit·condition으로 변환한다. 목적과 필수·선호 역할을 보존하며 원문 구절을 검증한다.
- 공식 사양은 속성으로 직접 조회한다. 통화 시간의 하한·상한·최댓값을 코드가 비교한다. NC 조건이 명시되면 그 조건의 값만 조회한다. 조건이 없으면 기존 파일럿의 최대 공시 통화 시간 정책을 적용한다.
- 사양이 누락되거나 충돌하면 미확인으로 기록한다. 최댓값 비교에서 다른 상품 값이 미확인이면 전체 카탈로그의 최댓값을 확정하지 않는다.
- 경험이 필요한 요구는 후보별 BM25 후기를 조회하고 LLM이 근거·인용문과 함께 판정한다. 인용문이 제공된 원문에 있는지 검사한다. 의미 판단의 정확성은 별도 검토 대상이다.
- 후보별 판단표의 필수 조건으로 적격 여부를 정한다. 선호는 적격 후보의 순서에 반영하고 여러 후보의 선호 순위는 LLM에 요청한다.
- 추천·대안·확인 필요 상태를 구조화해 반환한다. 사양 기반 이유는 검증한 값과 출처로 코드가 구성한다. 응답의 자연어 다듬기, 주장별 세밀한 claim 계약 및 제한적 재조회는 후속 구현 범위다.
- 기본 Python 실행과 상속한 graph() 진입점에서 같은 단계 함수를 호출한다. LangGraph 실행은 패키지가 설치된 환경에서 확인해야 한다.

## 같은 평가 조건

초기 16문항을 기본 평가로 사용하고, experiments.discovery_comparison.grade를 그대로 가져와 채점한다. 후속 12문항을 선택하면 기존 discovery_followup.score를 그대로 사용한다. 문항·정답·채점 함수·모델·사양·후기 해시를 실행 manifest에 기록한다.

개편 전의 저장 점수와 비교하며, --fresh-baseline을 주면 개편 전 구현도 같은 모델로 새로 실행한다. 호출 순서는 문항마다 교대한다. 고정 문항은 개발 과정에서 열람한 회귀 자료이므로 점수가 개선되어도 독립적인 일반화 성능으로 해석할 수 없다.

## 실행 결과

기존 32개를 포함해 전체 38개 테스트가 통과했다. 새 검사는 통화 5시간 조건의 적격 상품, 12시간 미일치, 미확인 멀티포인트, NC 조건 선택, 충돌 자료와 불완전한 최대값 비교를 포함한다. 일부 검사는 정답 구조화 계획을 주입하고 기존 채점 함수로 결과를 확인했다. LLM 쿼리 해석 성적을 측정한 값은 아니다.

실제 모델 호출은 P01의 새 구현과 재실행 기준선에서 각각 DNS 오류로 실패했다. 새 구현의 16문항 점수는 아직 생성되지 않았다.

## 재개

```sh
cd /Users/myoo/Desktop/myoo-dev/intentrag_legacy
.venv/bin/python -m experiments.revised_comparison --fresh-baseline --output runs/revised-initial16-paired
```

사용자 요청 하나를 새 구현으로 호출할 수 있다.

```sh
.venv/bin/python -m examples.discovery '5시간 이상 통화 가능한 이어폰 추천해 줘.' --architecture revised --trace
```

[개편 구현](../intentrag/revised/workflow.py) · [조건 계약](../intentrag/revised/contracts.py) · [속성 비교](../intentrag/revised/catalog.py) · [동일 문항 비교기](../experiments/revised_comparison.py) · [연결 오류](../runs/revised-initial16-paired/connection.json)
