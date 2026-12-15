# Implementation Roadmap

## 문제·선택·검증 범위

계획만 작성하고 끝내지 않되 연구 평가를 개발 반복으로 대체하지 않는 것이 목적이다. 기존 전체 교체와 별도 프레임워크 도입 대신 additive package와 공통 포트 실행기를 선택했다. 기존 데이터·검색·평가 도구는 유지하고 새 상태 경로를 독립 실행한다. 아래 완료는 명시한 범위에 한정한다.

| 단계 | 완료한 것 | 아직 남은 것 |
| --- | --- | --- |
| P0 Audit & Freeze | 초기/비교/revised 코드 감사, 관련 실행 재해석, 변경 전 55 tests, 소스 압축·154 hashes | Git 이력은 저장소 메타데이터 부재로 확인 불가 |
| P1 Research & Design | 공식 논문/구현 확인, A–D ADR, IR/상태/정책/알고리즘·RQ·평가 프로토콜 | 일부 공식 코드 본문·완전 재현 미확인. 신규성은 미입증 |
| P2 Minimal Prototype | typed IR, DAG 검증, 6상태 누적, 명시 행동/비용 점수, bounded loop, 단위 검사, 실제 데이터 4계획×3모드 행동 실행 | 자동 해석/의미 판정 성능 검증 미실행 |
| P3 Integration | 기존 상품·공식 사양·BM25 연결, 상품/구성 요소 범위, missing/conflict 처리, budget·error·trace·구조화 응답, 모델 포트 및 packaging | 실제 LLM 서비스 어댑터와 비용 계측 검증, 강제 취소·병렬·서비스 UI·확장 후보 생성은 미구현 |
| P4 Independent Evaluation | 데이터 역할·gold·지표·비교군·ablation·동결 설계 | 독립 데이터/인간 gold·일반 agent 비교·단일 요소 ablation 실행기 parity·동일 비용 계측·본실험 전부 미실행 |

## 사용 가능한 API

```python
from pathlib import Path
from intentrag.evidence import Budget, EvidenceDiscovery, Intent
from intentrag.evidence.adapters import SnapshotRetrieval

root = Path("/Users/myoo/Desktop/myoo-dev/intentrag_legacy")
port = SnapshotRetrieval.from_root(root)
engine = EvidenceDiscovery(port)
intent = Intent.model_validate_json(Path("my-plan.json").read_text())
result = engine.run_plan(intent, budget=Budget(), mode="adaptive")
```

`ModelPort`를 주입하면 `run(query, budget=Budget(llm_calls=..., tokens=...))`에서 자연어→IR와 경험 판정을 같은 예산으로 실행한다. 포트는 name, count_tokens(prompt), generate(prompt,max_output_tokens,timeout)를 구현하고 ModelReply(text,input_tokens,output_tokens)를 돌려준다. 계수기는 chat overhead까지 포함한 입력 토큰 상한, generate는 출력·timeout 보장을 제공해야 한다. 포트는 외부 API를 자동 선택하거나 키를 읽지 않는다. 기존 `experiments.llm.ApiModel`은 timeout=60과 생성 한도를 생성자에 고정하고 tokenizer 계약이 없어 그대로 억지로 재사용하지 않았다. 외부 호출 없이 core 통합을 검증했으며, 실제 API 어댑터 검증은 별도 소량 실행 범위와 전송 내용을 확정한 뒤 진행한다.

`run_plan`은 자동 해석의 필요성을 회피하기 위한 최종 제품이 아니라 알고리즘을 독립 검증하는 진입점이다. 숨겨진 fallback 모델이나 호출 재시도는 없다. 구조화 계획을 준 실험을 end-to-end 추천 성능으로 보고하지 않는다.

## 다음 구현의 순서와 채택 기준

1. 독립 주석 전에 표본 규모·family 커버리지·최소 유의미 효과를 정한다. 기존 36 assistant 주석은 사람 평가용 형식 검증에만 쓴다.
2. 공통 도구/예산을 가진 강한 QD·direct·generic agent를 완성하고 논문 재현 여부와 로컬 이식의 차이를 기록한다. 단일 요소 ablation을 별도로 구현한다.
3. 입력 토큰 계수·출력 cap·timeout·실사용 계측을 검증한 ModelPort를 연결한다. 새 원문 외부 전송과 호출량이 필요하면 이때 구체적으로 승인받는다.
4. 개발 자료에서 처음 지지 후 반례 미회수, conflict 해소 불가, model-disabled 재조회 낭비, 소수 후보 편향을 조사한다. 필요하다면 ‘모든 목적에 adaptive’ 대신 C 또는 B를 선택한다.
5. 요청·근거·코드·프롬프트·분석을 동결한 뒤 P4를 한 번의 사전 설계로 실행한다. 성능이 같거나 악화되면 그 결과를 보고하고 추가 복잡성을 제거할지 결정한다.

대규모 후보·외부 데이터 소스·관계 비교로 연구 범위를 근본 변경해야 하면 사용자 판단이 필요하다. 이번 P0–P3는 기존 독립 요청·Sony 스냅샷·공개 API 호환 범위 안에서 진행했다.
