# 대규모 문항 비교 실행

초기 16문항과 후속 12문항을 지원하는 실행기에 외부 JSON 배열·JSONL 입력을 추가했다. 문항 수의 고정 상한이 없으며 외부 파일에서는 같은 모델로 baseline_fresh와 revised를 실행한다. 기존 두 평가셋은 이전 채점 함수를 사용한다. 외부 정답은 후속 12문항에 사용한 score 함수를 사용한다.

## 포함한 128문항

experiments/datasets/scale-regression-128.jsonl은 공식 통화 시간 경계값 8개, 하한·상한, 멀티포인트 필수 여부, IPX4 필수 여부를 조합한 64개 조건을 각각 두 표현으로 작성했다. 104개 요청은 적격 상품이 있고, 24개는 고정 카탈로그에서 적격 상품이 없다.

연구자가 카탈로그에서 자동 산출한 합성 회귀 자료다. 128명의 독립 사용자 요청으로 해석할 수 없다. 두 표현은 family ID를 공유한다. 독립 요청 평가에는 별도의 수집 파일을 같은 형식으로 제공한다. 시드 사양의 최대 공시값 정책을 사용하며 가격·재고·일반적인 제품 품질 순위를 판정하지 않는다.

## 실행 명령

먼저 모델 호출 없이 데이터와 상품·출처 매핑을 확인한다.

```sh
cd /Users/myoo/Desktop/myoo-dev/intentrag_legacy
.venv/bin/python -m experiments.revised_comparison --cases experiments/datasets/scale-regression-128.jsonl --validate-only
```

같은 128문항에 기존 구현과 개편 구현을 새로 실행한다. 두 구현의 호출 순서는 문항마다 교대한다.

```sh
.venv/bin/python -m experiments.revised_comparison --cases experiments/datasets/scale-regression-128.jsonl --output runs/revised-scale-128
```

완료한 문항·구현 응답은 저장되고 같은 명령으로 이어갈 수 있다. 같은 프롬프트 응답을 재사용한다. 일시적인 timeout·429·일부 서버 오류는 최대 두 번 추가 재시도한다. 연결·인증 오류로 중단된 항목은 점수 분모에 추가하지 않는다. 검증 실패는 완료한 모델 실행의 실패로 센다. 코드나 데이터가 바뀌면 새 output 경로를 사용한다.

API 모델 호출을 실행하지 않고 검증과 회귀 테스트를 수행했다. 49개 테스트가 통과했다. 이번 128문항의 모델 성능 점수는 아직 생성하지 않았다.

## 결과 파일

results.json은 전체 summary, by_group, by_expected_status, paired, families, planned, 문항별 records를 포함한다. paired는 같은 문항에서 revised와 baseline_fresh가 모두 완료된 경우만 집계한다. 중간 저장에서는 두 구현의 완료 수가 다를 수 있으므로 total과 planned를 함께 확인한다.

개별 문항 파일은 해석·판정표·추천과 오류를 저장하고 calls에는 모델 입력·응답·사용량·시간이 저장된다. family 수는 작성 출처를 설명하는 메타데이터이며 독립 표본 수를 보장하지 않는다. 자동 점수는 출처 ID와 상품·상태의 일부 계약을 검사하고 인용 의미의 정확성은 별도로 검토해야 한다.

## 직접 만든 평가 파일

JSON 배열 또는 한 줄에 한 객체를 넣은 JSONL을 입력한다. 아래는 단일 문항 예시다.

```json
{
  "id": "Q001",
  "message": "한 번 충전해서 통화 다섯 시간은 가능한 이어폰을 골라줘.",
  "group": "implicit_duration",
  "family": "work-call-001",
  "provenance": "human_authored; independently_annotated",
  "gold": {
    "status": "ready",
    "allowed": ["sony.wf-1000xm4", "sony.wf-c500"],
    "forbidden": ["sony.wf-ls900n"],
    "sources": {
      "sony.wf-1000xm4": ["src.xm4.specs"],
      "sony.wf-c500": ["src.c500.specs"]
    }
  }
}
```

provenance에는 실제 작성·검토 경위를 기록한다. 여러 상품이 정답이면 allowed에 모두 적고, 확정 추천을 금지할 상품은 forbidden에 넣는다. status는 ready, no_match, insufficient_evidence, clarify를 지원한다. ready는 허용 상품별 출처가 필요하고 나머지 상태는 allowed가 빈 배열이어야 한다. 출처 ID는 현재 데이터에서 해당 상품과 연결되는 공식 자료·후기 ID를 사용한다.

위 예시의 provenance는 입력 형식 설명용이다. 예시 문장 자체의 독립 사용자 수집·이중 주석을 수행했다는 뜻으로 사용할 수 없다. 조건 조합과 상태의 주석 기준은 모델 출력을 보기 전에 고정해야 한다.

별도 경로에 같은 합성 자료를 재생성할 수 있다. 기존 파일이 있으면 덮어쓰지 않는다.

```sh
.venv/bin/python -m experiments.generate_scale_cases --output /tmp/scale-cases.jsonl
```
