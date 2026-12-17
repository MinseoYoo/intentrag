# 실제 구매 상품 재발견 평가

[KuaiSearch-Lite](https://huggingface.co/datasets/benchen4395/KuaiSearch/tree/16f555af360f6a86209f60eb1f12462f9e25be2c)의 recall_lite와 items_lite를 사용한다. 데이터와 모델 응답은 로컬 runs/purchase 아래에 저장한다.

프로젝트 루트에서 실행한다. build는 고정된 버전의 원본 두 파일이 없으면 내려받는다.

```sh
./experiments/purchase/run.sh build
./experiments/purchase/run.sh offline dev
./experiments/purchase/run.sh live dev
./experiments/purchase/run.sh live test
```

offline은 원문 BM25 기준선이다. live는 워크스페이스 .env의 LLM_MODEL, LLM_BASE_URL, LLM_API_KEY를 사용한다. 요청마다 원문으로 질의 두 쌍을 한 번에 만들고 각 방식의 상위 다섯 상품 제목을 같은 모델에 보내 최대 두 개를 추천받는다. 캐시가 없으면 요청당 최대 3회 호출한다. 모델별 프롬프트 캐시는 재시작 시 재사용한다. 세 번째 인수로 other를 지정하면 조건형 필터를 통과하지 않은 쿼리를 실행한다.

## 표본 구성과 해석

- 실제 구매가 있고 구매 상품이 모두 노출 목록에 있으며 노출 상품이 6개 이상인 검색만 사용한다. 정규화된 반복 쿼리와 같은 사용자의 같은 세션에서 첫 적합 기록만 남긴다. 원본 train/test를 합쳐 검색어 해시로 약 20% 개발, 80% 평가로 새로 나눈다. 원 논문의 분할과 다른 자체 벤치마크다.
- 중국어 키워드로 네 상품군과 기타를 분류한다. 조건 표현이 있고 일부 브랜드·모델 패턴이 없는 요청을 condition으로 둔다. 이 휴리스틱에는 오분류 가능성이 있다. 상품군·조건 유형별로 해시 순서의 개발 최대 20건, 평가 최대 80건을 고정한다. 제목이 누락된 세션은 제외한다. manifest.json에 단계별 건수와 데이터셋 해시를 기록한다.
- 구매 상품은 채점에만 사용한다. 원래 노출 순위를 해시로 섞고 각 방식에 같은 후보 제목을 제공한다. 한자 단일 글자와 연속 두 글자를 토큰으로 변환하고 BM25 결과 두 개를 reciprocal rank fusion(k=60)으로 합친다. 양의 점수를 얻은 후보만 순위에 포함한다.
- 주 지표는 Hit@5다. 구매한 상품 중 하나 이상이 상위 5개에 포함되면 성공이다. Hit@1, 첫 구매 상품 순위 역수 평균(MRR), 최대 두 개의 첫 추천 중 구매 상품 포함 비율을 함께 기록한다. 미검색은 0점이다. 승패는 같은 요청의 Hit@5 기준이다. 기타 상품군을 네 상품군의 평균에 섞지 않는다.
- 기존 플랫폼이 노출한 후보 안에서 관찰된 선택을 재현하는 실험이다. 전체 카탈로그의 후보 발굴, 구매 후 만족, 후기 근거의 정확성은 이 로그만으로 측정할 수 없다. 상품 제목의 근거 충분성은 별도 검토가 필요하다.

## 구성 요소 비교와 복잡도 라우터

앞의 build와 live 두 분할을 완료한 뒤 실행한다. A~E는 원문 순위 재계산과 저장된 결과를 사용한다. 아래 --live는 F의 추천 단계에 기존 조건별 검색어를 추가하며, 캐시와 재시도를 제외하면 요청당 최대 한 번 더 모델을 호출한다. 같은 모델 설정을 사용한다.

```sh
./experiments/purchase/ablation.sh dev --live
./experiments/purchase/ablation.sh test --live
PYTHONPATH=. .venv/bin/python experiments/purchase/router.py
```

A~E만 확인할 때는 두 ablation 명령에서 --live를 생략한다. 라우터는 두 분할 모두 A~F가 필요하다. 실행 결과는 runs/purchase의 ablation-*-ABCDEF.json 및 router-*.json에 저장된다. [연구 보고서](../../docs/reports/findings.md)에 전략별 정의, 적중률, 표본 한계가 있다. 외부 모델의 응답에 따라 재실행 결과는 달라질 수 있다.
