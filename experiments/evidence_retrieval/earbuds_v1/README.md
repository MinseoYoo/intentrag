# Earbuds v1 · 한국어 요청과 영어 상품 근거

목적은 동일 상품의 판매 페이지와 후기에서 필요한 근거를 함께 회수하는지 진단하는 것이다. 한국어 요청은 영어 후기를 보고 작성한 합성 문항이다. 실제 고객 로그나 사람 두 명이 검증한 정답이 아니다.

| 분할 | 가족 | 적격 | 해당 없음 | 근거 부족 | 합계 |
|---|---:|---:|---:|---:|---:|
| [개발](dataset/dev/queries.jsonl) | 15 | 30 | 10 | 5 | 45 |
| [평가](dataset/test/queries.jsonl) | 35 | 70 | 15 | 20 | 105 |
| [복합 경험 진단](dataset/joint/queries.jsonl) | 평가 주제 재조합 | 12 | 0 | 0 | 12 |

기본 50가족은 원문, 패러프레이즈, 조건 변경 각 한 건이다. dev/test 간 주제 ID와 기준 후기 ID는 겹치지 않는다. 제품과 표현 템플릿은 공유하며 비슷한 주제가 있을 수 있다. joint는 사양 힌트 없이 동일 상품에서 경험 두 가지를 찾는다. 11건은 기준 후기가 두 개, 1건은 한 후기 안의 서로 다른 구절이다. test와 독립 표본으로 합산하지 않는다.

## 출처와 범위

[McAuley Lab Amazon Reviews 2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/tree/2b6d039ed471f2ba5fd2acb718bf33b0a7e5598e/raw)의 Electronics. 원본 파일 두 개의 SHA-256을 extract.py에서 검사한다. 사용 및 재배포 전 원 데이터의 현행 조건을 확인한다. 후기 원문은 Git 제외 경로에만 두고 검색용 파일에는 작성자 ID, 별점, 이미지 등을 내보내지 않는다.

- 여러 브랜드가 섞인 연구용 카탈로그다. 영어 제목에 무선 이어폰 관련 표현이 있고 평가 수 300 이상이며 제목과 features에서 IP 표기 하나, Bluetooth 버전 하나가 추출되는 항목에서 32개를 선정했다. 정확한 고정 목록은 asins.txt다. 35,315건 중 verified_purchase가 참인 후기 33,593건을 사용한다.
- 상품 단위는 parent_asin이다. 하위 ASIN의 색상·세대·옵션이 섞일 수 있다. 개별 SKU 성능을 보장하지 않는다. 판매 페이지 표기는 제조사 공식 사양으로 간주하지 않는다.
- 평가 요청은 별점 4 이상 구매 인증 후기에서 키워드로 찾은 구절을 읽고 작성했다. 불만을 포함한 구절도 있다. 기준 후기는 15개 상품군에 편중되어 있다. 나머지 상품군도 검색에 참여한다. 부정적인 경험의 존재를 물으면 그 불만을 보고한 후기가 지지 근거다. 상품 추천이나 안전한 사용법을 뜻하지 않는다.

## 재생성과 검증

intentrag 루트에서 Python 3.11 이상으로 실행한다. 현재 작업 공간에는 생성된 corpus가 있어 검증만 실행할 수 있다.

```sh
D=experiments/evidence_retrieval/earbuds_v1
python "$D/score.py"
```

원본부터 재생성하려면 raw/meta_categories/meta_Electronics.jsonl과 raw/review_categories/Electronics.jsonl을 각각 meta.jsonl, reviews.jsonl로 준비한다. 아래는 로컬 보관본 경로다.

```sh
python "$D/extract.py" runs/local-archive/intentrag_legacy/runs/raw
python "$D/build.py"
shasum -a 256 -c "$D/dataset/checksums.txt"
python "$D/score.py"
```

build.py는 출력과 체크섬을 다시 쓴다. 재현성 비교에는 재생성 전 체크섬을 별도 보관한다.

## 입력과 정답

검색기에 dataset/{dev,test,joint}/queries.jsonl의 qid, query와 runs/earbuds/corpus/{listings,reviews}.jsonl만 제공한다. labels.jsonl, topics.tsv, witnesses.tsv, joint.tsv는 평가용이다. Sony 전용 ProductDiscovery에 직접 넣는 형식이 아니다. 한국어 요청의 영어 변환은 비교군에 공통 적용하고 기존 ASCII BM25에 한국어를 그대로 넣지 않는다.

- 상품별 judgments의 ip와 bluetooth는 판매 페이지 추출값과 정확히 일치하는지를 나타낸다. 상위 버전을 허용하지 않는다. listing:상품ID가 해당 표기의 출처다.
- review_witness 또는 review_witnesses의 span은 후기 text의 파이썬 문자 인덱스 [start,end)다. review:N은 필터링 전 32개 상품군의 추출 파일에서 1부터 세는 행 번호다. joint는 must 키 순서와 근거 순서가 같다.
- eligible은 한 상품에 대한 충분한 근거 묶음을 하나 이상 확인했다는 뜻이다. unjudged는 아직 심사하지 않은 조합이다. 누락된 상품이나 다른 근거를 오답으로 단정하지 않는다.
- no_match는 32개 판매 페이지의 IP와 Bluetooth 조합을 전수 비교해 일치 상품이 없음을 확인했다. insufficient_evidence는 일치 후보와 후기가 있지만 요청에 필요한 제조사 공식 문서가 코퍼스에 없다. 공식 문서 요구만으로 상태를 맞힐 수 있는 합성 패턴이므로 실제 불확실성 처리 능력으로 일반화하지 않는다.

## 채점

각 요청에 한 줄씩 예측한다. 아래 값은 형식 예시다.

```json
{"qid":"요청ID","status":"eligible","source_ids":["listing:상품ID","review:행번호"]}
```

```sh
python "$D/score.py" test runs/predictions.jsonl
```

status는 eligible, no_match, insufficient_evidence 중 하나다. 판매 페이지 조회는 별도이며 후기 ID는 중복 없이 최대 12개다. 상태별 correct는 상태 정답 수다. reference_recovered / eligible은 알려진 근거 묶음을 모두 가져온 요청의 비율이다. 구절의 의미, 생성 답변의 정확도, 전체 추천 성공률을 채점하지 않는다. 비교 실험 전 검색 결과를 여러 검색기에서 풀링하고 두 평가자가 독립적으로 추가 근거와 반례를 판정해 sufficient_sets를 확장해야 한다. 고정된 검색 비용과 시나리오 가족별 결과도 별도로 보고한다.

## 세 가지 BM25 검색 방식 일괄 실행

프로젝트 가상환경에 패키지가 설치된 상태에서 intentrag 루트에서 실행한다.

```bash
./experiments/evidence_retrieval/earbuds_v1/run.sh --offline
```

위 명령은 전 분할에서 후기 12개와 로컬 한영 키워드 사전을 사용한다. --offline을 생략하면 설정된 모델을 호출한다. corpus가 없으면 EARBUDS_RAW 또는 기존 보관 경로의 원본으로 복원한다. 체크섬이 다르면 중단한다. 출력은 runs/earbuds/offline/all-12/에 저장되며 같은 옵션으로 재실행하면 갱신된다.

- whole은 전체 요청 검색 1회, multi는 일반 재작성 2회, requirements는 경험 조건별 검색 2회다. 조건이 하나면 두 번째 표현을 사용한다. 공통 사양 필터를 먼저 적용하며 후보가 없으면 검색을 생략한다. BM25 통계는 전체 후기에서 계산한다. 다중 검색은 순위별로 번갈아 합치고 중복을 제거한다.
- report.md는 분할별 기준 근거 회수 건수, summary.json은 비교별 승패무와 사용량, 분할별 JSONL은 요청별 후보와 검색어, 근거 ID 및 검색 시간을 제공한다. 같은 상품의 알려진 충분 근거 묶음 전체를 가져오면 성공이다. no_match와 insufficient_evidence는 로그에 포함하고 회수율 분모에서는 제외한다.
- 로컬 사전과 분리 규칙은 평가 문항 어휘를 참고한 점검용이다. 실제 IntentRAG 추천이나 독립 검증 성능으로 해석하지 않는다. 공통 예산은 후기 개수이며 토큰 수는 통제하지 않는다.

```bash
D=experiments/evidence_retrieval/earbuds_v1
"$D/run.sh" --offline --split dev --budget 6 --out runs/earbuds/dev6
# OPENAI_API_KEY와 OPENAI_MODEL이 설정된 경우 유료 실행
"$D/run.sh" --model "${OPENAI_MODEL:?Set OPENAI_MODEL}"
```

--model을 지정하면 고객 요청 텍스트만 OpenAI로 전송해 한 번에 세 방식의 영어 질의를 생성한다. 후보가 있는 요청당 기본 1회로 현재 전체 137회이며 형식 오류는 최대 2회 추가 재시도한다. 호출별 출력 상한은 4,000 토큰이다. 응답은 모델과 프롬프트를 포함한 요청 해시로 출력 폴더의 상위 plan-cache/에 저장한다. 실패 시 동일 명령으로 캐시를 재사용한다. 모델별 결과 보존에는 --out으로 다른 경로를 지정한다. 기본 유료 결과는 runs/earbuds/live/all-12/에 기록한다.

모델이 whole에 검색어를 여러 개 반환하면 첫 번째만 사용해 검색 1회 조건을 유지한다. 기존 invalid 응답도 이 규칙으로 유효하면 재사용한다. multi와 requirements는 각각 두 검색어를 요구한다.

## 복합 경험 12문항의 블라인드 재판정

```sh
D=experiments/evidence_retrieval/earbuds_v1
python "$D/pool.py" prepare runs/earbuds/live/all-12/joint.jsonl runs/earbuds/joint-pool-v1
python "$D/pool.py" score runs/earbuds/joint-pool-v1 reviewer-a.jsonl reviewer-b.jsonl
```

prepare는 새 디렉터리에 검색 방식별 후기의 합집합과 기존 기준 후기를 모은다. 평가자에게는 각각 blind.jsonl의 복사본을 제공한다. key.jsonl은 운영자가 보관한다. 각 조건의 judgments 값을 {"relation":"supports","quote":"원문에 있는 영어 구절"} 형태로 채운다. supports는 요청에서 찾는 경험이 실제 보고됐다는 뜻이며 부정적인 구매 경험도 포함한다. contradicts는 그 경험과 반대되는 진술, related는 주제만 관련된 경우, irrelevant는 무관한 경우다. supports와 contradicts는 원문 인용을 요구한다. 모델명과 대상 제품을 혼동하는 비교 서술도 문맥을 보고 판정한다.

두 평가자의 관계 판정이 다르면 score가 조정할 item_id를 반환한다. 해당 행을 독립적으로 검토하고 점검한 모든 조건 판정을 별도 파일에 넣어 --adjudicated 파일명으로 다시 실행한다. 부분 판정으로 성능을 집계하지 않는다. 조건마다 구매 경험이 존재하는지를 묻는 평가이므로 같은 상품에서 모든 조건의 지지 후기를 하나 이상 찾으면 성공이다. 반대 경험이 있는 다른 구매자도 존재할 수 있다. 이 점수는 풀 안에서의 근거 충분성을 측정한다.
