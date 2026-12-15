# Architecture Audit

2026-12-15. 문제는 현재 구현의 실제 통제력과 실험의 증거 수준을 구분하는 것이다. 문서 추정 대신 공개 진입점·실행 함수·계약·실험 원본을 대조했다. 새 구조를 선택하기 전의 소스가 `archive/architecture-freeze-20261215/baseline.tar.gz`에 있다.

## 확인 범위와 이력의 한계

`README.md`, `AGENTS.md`, `plans/{next,benchmark,IntentRAG-Research-Direction,IntentRAG-Architecture-Revision}.md`, `experiments/README.md`, `docs/source-baseline*.{md,json}`, 관련 보고서·실행기의 코드, 현재 `intentrag/` 전체, 테스트, `runs/`의 관련 manifest·results를 확인했다. `runs/` 전체 26GB를 무차별 복사하거나 전부 재실행하지 않았다. 개발 환경의 `.git`과 상위 `.git`이 없고 `git log`/`git status`는 실패했다. 따라서 커밋별 변경 원인·미커밋 변경 여부는 확인 불가다. 날짜 있는 문서와 소스 해시, 저장 실행으로 관측 가능한 이력만 기록한다.

변경 전 기본 테스트는 55개 통과했다. 107개 소스·문서·테스트 파일을 압축 보존하고 데이터와 주요 실행 결과까지 154개 파일의 SHA-256을 기록했다. 키와 `.env`, 원문 전체 덤프는 압축에 포함하지 않았다. 기존 데이터와 실행 디렉토리는 유지했다.

## 세 구현의 실제 흐름

| 경로 | 표현·검색·판정 | 현재 위치 |
| --- | --- | --- |
| 초기 라이브러리 | `plan.Plan(rules, aspects, edges)`; 모델 응답을 코드 집합으로 파싱·원문 단서로 prune; 사양–목적 연결마다 후보 교집합; 목적별 사전 BM25 순위에서 균등 배분; 추출 응답 | `engine.IntentRAG`, `plan.{decode,prune,execute}`, `ReviewIndex` |
| 비교 실행기 | `discovery.Plan`의 목적·요구·원문·역할·명시/추정; 직접/분해/힌트/목적별 분기; 전역 BM25 후 후보 필터, 필요 시 재순위화; LLM 추천과 상품·출처 검사 | `discovery.Discovery` |
| 최근 공개 구현 | `PurchasePlan → Goal → Criterion(attribute,operator,value,role,condition,search)`; 공식 사양 직접 판정; 공식 필수 충족 후보만 후기 조회; LLM 경험 판정; 표 기반 적격·선호·명시 순위·응답 | `ProductDiscovery = revised.RevisedDiscovery` |

```mermaid
flowchart TD
    Q["단일 구매 요청"] --> I["PurchasePlan 해석"]
    I --> C{"필수 해석 모호함?"}
    C -->|예| A["확인 요청"]
    C -->|아니오| F["공식 사양 직접 비교"]
    F --> E["공식 필수 조건 통과 후보"]
    E --> R["경험별 BM25 한 차례 조회"]
    R --> J["LLM 경험 판정·인용 검사"]
    J --> T["상품별 met/violated/unknown 표"]
    T --> D["필수 적격 → 선호·수치 순위 → 응답"]
```

## 코드 근거별 감사

| 검토 항목 | 판단 및 근거 |
| --- | --- |
| 의도가 검색 전략을 바꾸는가 | **그렇다, 제한적이다.** `RevisedDiscovery.retrieve`가 공식 속성과 경험을 나누고, 사양 필수 판정으로 후기 후보를 줄인다. 초기 `plan.execute`도 목적별 연결의 교집합을 실제 조회 대상에 사용한다. 단순 라벨 라우터라고 단정할 수 없다. |
| 검색 전에 해석을 확정하는가 | **실행상 그렇다.** `Discovery.run`의 interpret/retrieve/recommend 고정 순서이며 결과를 해석에 돌려주는 경로는 없다. 경험 판정은 검색 이후다. |
| 요구와 근거의 의존성 | 사양 필터 → 후기 후보라는 암묵 의존성과 초기 목적별 edges는 있다. 최근 계약에는 요구별 명시 취득 선행 관계, 조건부 요구 또는 검색 결과로 채워지는 변수가 없다. |
| 결과에 따른 판단 수정 | 검색 후 후보 판정과 선호 정렬은 가능하다. 재검색·재해석·근거 누적은 없다. `graph()` 역시 같은 3단계 선형 래퍼다. |
| 정보 획득 순서·예산 | 공식 확인을 먼저 하므로 비싼 후기 검색을 줄일 수 있다. 후기 문서 예산은 요청 전체 `review_budget`을 사용한다. 선택 비용·기대 이득·LLM 토큰/호출·시간 예산은 명시 관리하지 않는다. 경험 quota를 남은 예산에서 반복 나누므로 항목 순서에 배분이 영향받는다. |
| 상품별 상태 | **있다.** `table[pid][criterion.id]`가 독립 판정을 저장한다. 다만 단일 결과표이며 취득 시도·이력·다음 행동과 결합되지 않는다. |
| 범위·역할 | 최근 구현의 goal이 함께 적용되는 요구를 묶고 독립 응답 goal을 분리한다. must/prefer/verify를 보존한다. 구성 요소(case/earbud)나 임의 대상 집합·조건부 적용은 명시 필드가 없다. |
| 부족과 불충족 구분 | **이미 구분한다.** unknown과 violated를 나누고, unknown을 추천 대안의 uncertainty에 남긴다. 충돌·누락·검색 실패의 unknown 내부 구분은 불충분하다. |
| 검색 실패와 추론 실패 | 실험 러너가 외부 연결 오류와 출력 검증 오류를 기록한다. 그러나 각 상품·요구 cell에서 ‘미회수’, ‘관련 없음’, ‘의미 추론 실패’를 구분하는 실행 상태·오류 구조는 없다. |
| 근거 검증 | 공식 `Catalog.lookup`은 같은 조건 값의 합의를 검사한다. 충돌 시 값과 출처를 지운 unknown이다. 경험은 출처 ID·상품 귀속·원문 인용의 존재를 검사한다. 인용이 요구를 함의하는지는 LLM 판정이다. 검증기는 환경·개인차·대표성을 자동 입증하지 못한다. |
| 순위·응답 | `recommend`는 must 전체 met 후보만 정렬한다. 선호 met 수, 일부 주관적 다기준 LLM 순위, 공식 ranking 순서다. 선택적 질문은 필수 적격 추천을 막지 않는다. 순위는 적격 후보 내부에서만 적용한다. |
| 중복 출처 영향 | 후기 `reviews`가 source ID로 전역 중복 제거된다. 최초 저장한 requirement만 남으므로 같은 후기가 다른 요구에 재사용된 이력을 표현하지 못한다. 상품별 문서 할당도 보장하지 않는다. |

LLM은 해석·경험 관련성/함의·일부 선호 trade-off를 담당한다. 결정론 코드는 수치·조건 모드·적격·인용 정합성·출처 구성·공식 수치 순위를 담당한다. 따라서 전면 재작성보다 상태와 정책의 분리를 추가할 근거가 강하다.

## 변경 전파와 문서 불일치

최근 `revised.contracts`는 `discovery.Record`를 import하고, workflow는 `Discovery`를 상속한다. 그 결과 계약만 쓰더라도 BM25/파일 로딩을 아는 비교 실행기와 결합된다. 최상위 패키지 import는 초기 LlamaIndex 엔진까지 로딩한다. 최근 공식 판정은 별도 Catalog지만 전체 실행·LLM 호출·예산·응답이 한 workflow에 모였다. 새 경로는 독립 계약·포트를 사용하되 기존 BM25만 어댑터에서 재사용한다. 최상위 import 구조까지 바꾸면 기존 사용자에 영향이 있어 이번에는 유지했다.

README 첫 소개는 ‘후기 검색 라이브러리’에 머물고 제품 north star와 어긋난다. `plans/next.md`의 일부 단계와 `reports/revised-implementation.md`의 연결 실패는 당시 기록이며, 뒤의 실행 결과가 최신이다. `docs/source-baseline.md`의 45/52개 테스트는 각 시점 수치다. 이번 시작 시점 실제 전체는 55개였다. 역사적 결과를 삭제하지 않고 새 문서 링크로 최신 상태를 알린다.

## 기존 실험의 재해석

| 자료 | 확인한 관측 | 분류·해석 |
| --- | --- | --- |
| 120·132 합성 문항, 목적 guard replay, 초기 16·후속 12, 128 열거/변형 | 반복 열람·규칙/프롬프트 수정·회귀 실행에 사용 | **Engineering Validation**. 구현 오류와 변경 영향 확인. 독립 일반화 점수로 사용 금지 |
| `runs/revised-scale-128/results.json` | 계획 128 중 실행 75; revised 71, fresh baseline 73; 1승 3패 71무 | 회귀 실행의 부분 관측. 새로운 구조의 효과를 지지하지 않는다. 75와 128을 별도 독립 데이터셋으로 세지 않는다. |
| `runs/revised-value-ranking-v2-128/results.json` | revised 128/128, fresh 127/128, 오류 0/1; 1승 0패 127무 | 이미 본 같은 데이터 계열의 **Engineering Validation**. 후속 만점이 초기 부분실행의 연구 가설을 입증하지 않는다. |
| `runs/revised-value-ranking-v2-16/results.json` | revised 16/16, fresh baseline 14/16 | 개발 회귀에서 동작 차이. 여러 모듈 동시 변경과 생성 변동 때문에 표현 분리 한 요소의 효과로 귀속 불가 |
| 초기 그래프/최적 순차 94/120 동률; ID 차단 신규 합성 8개 | 고정 계획·작은 합성 자료에서 전달 경로의 영향 | **Exploratory Experiment**. 정보 의존성의 작동 조건 발견. 그래프의 보편적 우위 근거 없음 |
| 실제 후기 순위 9종·635 pooled 판정, 36개 assistant 주석 | 제한된 주제·불완전 관련도, 동일 모델 다중 판정; 독립 사람 검토 전 | **Exploratory Experiment**. 표집·관련도·함의 오류 탐색. 완전 gold나 인간 독립 검증으로 부르지 않는다. |
| 별도 사용자 과제·`benchmark.md` | 참가자/독립 요청 0건으로 기록 | **Research Evaluation은 설계만 있음**. 현재 열람한 결과에서 방법론의 독립 검증 완료를 확인하지 못했다. |

## 선택·한계·검증

선택은 기존 실행기를 보존하고 상품×요구 근거 상태를 별도 실행 경로로 확장하는 것이다. 단순 프롬프트 개선은 적응적 행동 이력을 만들지 못하고, 전면 그래프 프레임워크 도입은 근거 없이 변경 범위를 키운다. 감사는 정적 코드와 기록에 기반하므로 실제 고객 행동·LLM 의미 정확도는 판단하지 못한다. 동결 파일 해시 대조, 기존 테스트, 새 행동 대조 및 P4 독립 평가로 검증한다.
