# Sony 첫 응답 회귀 평가 v1

intentrag 루트에서 저장된 실제 응답을 재채점한다.

```sh
.venv/bin/python experiments/golden_v1/evaluate.py
```

아키텍처를 변경한 뒤 같은 모델 설정과 코퍼스로 새 응답을 생성하고 기준선과 비교한다. 첫 명령은 워크스페이스 .env를 읽으며 API 비용이 발생한다. 출력 파일명은 실행마다 새로 지정한다.

```sh
PYTHONPATH=. .venv/bin/python experiments/golden_v1/run.py live:complete runs/golden/candidate-01.jsonl
.venv/bin/python experiments/golden_v1/evaluate.py runs/golden/candidate-01.jsonl
```

기준선은 2026-12-17 Sony 파일럿의 저장된 IntentRAG 출력이다. 원실험 모델은 gpt-5.4-mini-2026-03-17이다. 모델을 바꾸면 동일 모델로 변경 전후 응답을 따로 보관해야 아키텍처 효과를 해석할 수 있다. 5개 요청은 개발에 공개된 회귀 사례이며 라벨은 독립 평가자 검토 전이다. 채점 범위는 첫 그룹의 상태·구매 목적, 모든 확정 추천의 적격성·필수 출처, 구조화된 대안의 불확실성이다. 자연어 설명의 의미 정확도는 별도 검토 대상이다. v1 파일을 고정하며 판정 기준을 바꾸면 별도 버전에서 두 시스템을 함께 재채점한다.
