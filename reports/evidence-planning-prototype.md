# Evidence Planning · 구현 및 행동 검증

2026-12-15. **핵심 알고리즘의 최소 프로토타입과 기존 데이터·BM25 통합을 구현했다. 추천 성능 우위나 독립 연구 평가 완료를 의미하지 않는다.**

## 무엇을 바꿨는가

기존 파이프라인은 보존하고 `intentrag.evidence`를 추가했다. 목적·필수/선호·대상·환경·근거 종류·의존성을 typed IR로 표현한다. 상품×요구의 UNRESOLVED/SUPPORTED/CONTRADICTED/INSUFFICIENT/CONFLICTING/NOT_APPLICABLE 상태와 출처·구절·판정 이유·시도·오류를 누적한다. 취득 선행 관계, 상대 비용 점수, 공식 반증 후보 제외, 제한적 추가 조회와 종료를 코드가 결정한다.

기존 `ProductDiscovery`, `RevisedDiscovery`, 초기 `IntentRAG`, 상품·후기·실험 결과는 유지했다. 현재 폴더에 `.git`이 없어 커밋 이력 확인·Git 태그는 불가했다. 변경 전 소스 107개 압축과 데이터/실행 포함 154개 파일 해시를 `archive/architecture-freeze-20261215`에 보존했다. 실제 기존 소스 파일의 변경 여부도 동결 해시와 대조했다.

## 설계 선택

A 고정 파이프라인, B 근거 목록, C 취득 의존성, D 상태 기반 적응을 비교하고 B를 공통 기반으로 C/D를 옵션으로 구현했다. 단순한 typed list와 ID 참조만 사용하며 별도 Graph/Agent Framework를 도입하지 않았다. 논문 조사에서 명시 계획·DAG·상태 기반 재검색은 이미 선행한다. 차별화 가능성은 구매 조건의 역할/범위와 부족·반증·충돌의 보존이 실제 첫 추천에 주는 효과이며 아직 가설이다. [선행연구](../docs/evidence-planning/related-work.md)

## 실제 로컬 스냅샷 실행

사용한 자료는 기존 Sony 3종 카탈로그·공식 사양과 `runs/full/reviews.jsonl`의 4,726건이다. 입력은 4개 **수기 구조화 개발 계획**이며 자동 자연어 해석 점수가 아니다. 의미 판정 모델을 비활성으로 두어 BM25 관련성이 경험 충족으로 승격되지 않게 했다. API 호출·새 데이터 수집·후기 외부 전송은 0이다.

| 계획 | structured 호출/문서 | dependency 호출/문서 | adaptive 호출/문서 | 응답 관측 |
| --- | ---: | ---: | ---: | --- |
| 공식 통화 5.5시간 이상 | 3 / 3 | 3 / 3 | 3 / 3 | 세 모드 모두 사양이 확인된 XM4 추천 |
| 같은 필수 조건 + 착용감 선호 | 6 / 12 | 4 / 6 | 5 / 9 | 같은 적격 추천과 착용감 미확인. 적응은 탈락 상품 후기 조회 생략 후 남은 상품 추가 조회 |
| 케이스 IPX4 필수 | 3 / 0 | 3 / 0 | 3 / 0 | product 사양을 case로 전용하지 않고 insufficient_evidence |
| 착용감 경험 근거 필수 | 3 / 9 | 3 / 9 | 6 / 18 | 의미 판정 비활성으로 모두 insufficient_evidence. 추가 조회의 판단 이득 없음 |

여기의 호출은 **product×requirement 포트 호출**이다. legacy의 전역 BM25·공식 batch 조회와 실비용 단위가 다르므로 두 구현의 숫자를 직접 비교하지 않았다. 첫 모드 실행은 공통 카탈로그 3종을 조회하므로 ‘단순 요청 전체 1회’라고 보고하지 않는다. 단위 검사에서 대상 1개인 공식 요청이 1회로 끝남을 확인했다.

동적 정책은 언제나 이득이 아니다. 위 복합 사례에서도 dependency보다 추가 1회·3문서를 사용하고 결과는 같았다. 경험 전용 사례에서는 호출과 문서를 두 배 써도 판단이 나아지지 않았다. 의미 판정이 없는 조건에서 생긴 낭비이므로 이 결과를 실제 모델 적용의 비용 효과로 일반화하지 않는다. 부족하다는 상태만으로 재조회를 켜는 휴리스틱은 효용을 과대평가할 수 있다는 한계를 드러낸다.

Legacy `RevisedDiscovery`도 같은 복합 요청의 공식 조건·경험 요구를 주입해 실제 실행했다. 판정 모델 대신 빈 findings를 돌려주었으며, 공식 적격과 experience unknown을 만드는 한 차례 검색 흐름을 확인했다. 이 baseline은 자동 해석 성능 비교가 아니며 동등 비용 실험도 아니다.

## 단위 검사와 검증 상태

새 검사 33개는 ID/cycle/불확실 must 거부, 단순 단일 행동, 공식 반증 후 pruning, dependency의 행동 순서 변화, 부족→지지, 반증→충돌, 충돌 보존, product/case 범위, 다중 goal 분리, unknown과 부정 분리, 인용/context 오류, 모델/검색 실패 분리, 호출·문서·모델·토큰 한도, 순위 불완전성 등을 확인한다. 의미 판정 fixture는 제어된 알고리즘 검사이지 실제 모델 성능이 아니다.

| 검사 | 결과 |
| --- | --- |
| 변경 전 기본 unittest | 55개 통과 |
| 변경 후 기본 unittest | 88개 통과(기존55+새33) |
| 보관된 archive unittest | 40개 통과 |
| 새 코드·실행기·테스트 ruff | 통과 |
| wheel | 빌드 성공, evidence 5개 모듈 포함 확인 |
| uv lock --check --offline | 로컬 uv 0.9.18이 macOS system-configuration의 NULL object panic으로 실패. 잠금 명령 완료 주장 불가 |
| 의존성 대체 점검 | pyproject의 dependencies/dev/build-system 및 uv.lock을 동결본과 대조. 패키지 포함 목록 외 의존성 변경 없음 |

## 재현과 기록

```sh
.venv/bin/python -m experiments.evidence_prototype --output runs/evidence-planning-my-run
.venv/bin/python -m unittest discover
.venv/bin/python -m unittest discover -s archive/tests
.venv/bin/ruff check intentrag/evidence tests/test_evidence_planning.py experiments/evidence_prototype.py
```

최초 실행 `runs/evidence-planning-prototype-20261215`와 최종 소스 실행 `runs/evidence-planning-final-20261215`를 따로 보존했다. 각 실행에 입력·알고리즘·설정 해시 manifest, plan별 3모드 전체 상태와 trace, usage·stop reason·요약, legacy 상태가 있다. 실행 시간은 실측 비결정 값이다. source IDs·선택 행동·판정 상태는 같은 입력에서 재현할 수 있다. source 정합성·기존 구현 보존 검증 기록은 최종 폴더의 `verification.json`에 있다.

## 남은 범위

자연어 해석과 경험 판정의 실제 모델 검증, 모든 비교군의 도구/비용 parity, 독립 인간 gold, 단일 요소 ablation 실행, 자동 충돌 해소, 대규모 후보 생성·관계 비교, 후기의 환경/개인차 정규화, 취소 가능한 I/O와 운영 UI가 남아 있다. ModelPort는 입력 토큰 상한·출력 cap·timeout·실사용량 계약까지 제공하지만 실제 외부 API 어댑터는 이번에 연결·전송하지 않았다.

P4의 문항 수와 정책 가중치를 최종 확정하기 전 새 평가를 시작하지 않는다. 기존 128 만점 회귀를 다시 돌려 새 알고리즘의 우수성을 입증하려 하지 않는다. 다음 연구 판단은 B/C 대비 D의 추가 비용을 정당화할 요청이 존재하는지, 그리고 범위/근거 상태의 보존이 일반 분해·agent 기준선보다 실제 구매 목적 충족을 개선하는지다. [평가 프로토콜](../docs/evidence-planning/evaluation.md) · [구현 로드맵](../docs/evidence-planning/roadmap.md)
