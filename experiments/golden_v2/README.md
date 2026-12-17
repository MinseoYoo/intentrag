# Sony 첫 응답 평가 v2

23개 개발 요청과 20개 최종 확인용 요청을 각각 13개와 17개 가족으로 묶었다. 같은 가족 ID는 분할을 넘지 않는다. 동일한 세 제품과 제한된 공식 자료를 공유하므로 가족 간 통계적 독립성까지 검증한 자료는 아니다. 문항은 합성했으며 정답은 스냅샷 기준 Silver다. 기존 회귀 5개는 별도 집계한다.

평가기는 v1의 judge를 그대로 사용한다. 기준선과 후보에 같은 문항, 제품, 공식 자료, 후기 스냅샷을 적용한다. 기준 해시를 lock.json에서 확인한다. 승인된 대체 출처 묶음과 제품별 근거 ID는 labels 파일의 required에 있다. 후기와 공식 문서를 구분하며 공식 확인을 요구한 문항에서 문서에 없는 속성은 미확인이다. 현재 가격·배송 등 스냅샷으로 확인할 수 없는 제약도 포함한다. no_match는 명시한 등급이나 수치가 모든 후보에서 위반된 경우다. 독립 검토 전 라벨이나 가족 이름을 일반화 성능의 증거로 사용하기에는 제한이 있다.

intentrag 루트에서 다음 명령을 실행한다. capture는 루트 .env로 모델을 호출하며 출력 경로는 새 파일이어야 한다. 실행 예외는 원인과 함께 남기고 해당 요청은 실패로 센다.

```sh
PYTHONPATH=. .venv/bin/python experiments/golden_v2/bench.py capture runs/golden/next.jsonl
.venv/bin/python experiments/golden_v2/bench.py compare runs/golden/before-v2.jsonl runs/golden/next.jsonl
```

최종 확인 시 두 버전 모두 같은 --split final 옵션을 지정한다. 개발 중에는 dev 결과만 사용한다. 한 번씩 생성한 응답은 모델 변동도 포함하므로 정책 변경의 효과는 저장된 trace의 recommend 재실행과 함께 해석한다.
