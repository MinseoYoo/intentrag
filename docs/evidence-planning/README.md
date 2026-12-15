# Evidence Planning 개편 · 2026-12-15

브랜드 공식몰의 상품명 없는 단일 구매 요청을 처리한다는 제품 목적을 유지한다. 구매 요구를 근거 확보 과제로 표현하고, 조회 결과에 따라 다음 조회를 결정하는 **실행 가능한 연구 프로토타입**을 추가했다. 우수성이나 신규 알고리즘의 학술적 독창성은 아직 입증하지 않았다.

## 문서와 구현

| 산출물 | 위치 |
| --- | --- |
| 현재 구조·실험 재해석 | [Architecture Audit](audit.md) |
| 논문·공식 구현 조사 | [Related Work Review](related-work.md) |
| A–D 비교와 선택 | [Architecture Decision Record](decision.md) |
| 요청 중간 표현 | [Intent Representation](intent.md) |
| 근거·상태 전이 | [Evidence State](state.md) |
| 행동 선택·예산 | [Retrieval Policy](policy.md) |
| 입력·출력·알고리즘 | [Core Algorithm](algorithm.md) |
| 연구 질문·반증 조건 | [Research Overview](research.md) |
| 데이터·비교군·지표·라벨 | [Evaluation Protocol](evaluation.md) |
| 구현·실행·남은 작업 | [Implementation Roadmap](roadmap.md) |
| 로컬 행동 검증 결과 | [Prototype Report](../../reports/evidence-planning-prototype.md) |

소스는 `intentrag/evidence/{domain,policy,application,adapters}.py`다. `domain`과 `policy`는 외부 검색기·LLM·Agent Framework를 import하지 않는다. `application`은 포트로 실행하며 `adapters`만 기존 BM25와 파일을 안다.

기존 `IntentRAG`, `Discovery`, `ProductDiscovery`/`RevisedDiscovery`는 유지한다. 새 경로를 기본값으로 바꾸지 않았다. Git 메타데이터가 없는 작업 폴더이므로 변경 전 파일은 [동결 스냅샷](../../archive/architecture-freeze-20261215/manifest.json)과 `baseline.tar.gz`로 보존했다. 이 보존을 Git 태그나 커밋으로 표현하지 않는다.

## 실행

프로젝트 루트에서 다음을 실행한다. 기존 출력 경로는 덮어쓰지 않는다.

```sh
.venv/bin/python -m unittest tests.test_evidence_planning -v
.venv/bin/python -m experiments.evidence_prototype --output runs/evidence-planning-new-run
```

이 명령은 기존 로컬 스냅샷만 읽는다. 입력 해석은 수기 구조화 계획이며 의미 판정은 비활성이다. 후기 검색 결과는 자동으로 충족 근거가 되지 않는다. API 비용과 외부 전송은 0이다. 실제 모델의 자연어 해석과 경험 판정은 `ModelPort`를 명시적으로 주입해야 한다. `Budget()`의 모델 호출·토큰 기본값은 0이다.

## 적용 범위

필수·선호·사실 확인, 상품·구성 요소 범위, 조건별 사양, 취득 순서, 조건부 적용, 여섯 근거 상태, 제한적 재검색, 공식 반증 후보 제거, 근거 기반 구조화 응답을 구현했다. 실행 결과에 선택지·점수·선택 행동·이전/이후 상태·출처·오류·사용량이 남는다.

새 후보의 무제한 탐색, 요청 해석의 자동 재작성, 소스 신뢰도의 학습·보정, 후기 대표성 추정, 일반 논리식·관계 비교, 동시 실행, HTTP 서비스와 자연어 문장 다듬기는 구현하지 않았다. 현재 카탈로그 3종 전체가 후보 우주다. 대규모 연구 평가와 독립 정답 확보는 P4로 남겼다.
