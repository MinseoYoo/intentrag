# 이전 실험 아카이브

현재 평가 진입점과 입력은 [실험 실행서](../experiments/README.md)에 정리했다. 이전 결과를 재현하는 명령은 프로젝트 루트에서 실행한다.

| 위치 | 보관한 자료 |
|---|---|
| [실험](experiments/) | 초기 라우팅 코드, 후속 진단 도구, 이전 결과와 로그 |
| [Sony 파일럿](pilot/sony/) | 바람 속 송화 파일럿 코드, 시나리오, 예비 판정 |
| [계획](plans/) · [조사](references/) | 초기 제품 범위, 복합 의도 계획, 자료 조사 |
| `archive/runs/` | 이전 실행의 로컬 출력과 API 응답 캐시. 후기 원문과 채점 자료가 포함될 수 있으며 Git에서 제외한다. |

초기 가상 쇼핑 파일럿과 표본 조사 문서 일부는 기존 보고서에 경로만 남아 있다.

## 초기 P0·P1 평가와 테스트

`archive/experiments/`에 초기 P0 질문 생성·재현·오류 집계·민감도 분석과 초기 P1 답변·인용 실행기를 보관했다. `archive/experiments/results/`에는 대응하는 P0 오류표·민감도 결과와 P0–P1 인용 실험 결과가 있다. 초기 실행기는 `python -m archive.experiments.p0`, `python -m archive.experiments.p1`처럼 보관 경로로 실행한다. 현재 SDK 회귀와 후속 평가가 사용하는 120문항 입력, 고정 검색 자료, 공통 실행 코드는 기존 경로에서 사용한다.

프로젝트 루트에서 현재 테스트는 `.venv/bin/python -m unittest discover`, 보관한 초기 P0·파일럿·Sony 라우팅 테스트는 `.venv/bin/python -m unittest discover -s archive/tests`로 각각 실행한다.
