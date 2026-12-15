# IntentRAG 후속 실험 기록

## 2026-12-12 결정 · 현 표본에서 독립 비교 보류

[원본 검증 기록](results/sony-manifest.json)에 따르면 메타데이터 1,610,012행과 리뷰 43,886,944행의 체크섬이 고정 배포본과 일치했다. 제목과 일치하는 parent 186개에서 후기 6,803행을 찾았고, 개별 ASIN과 parent가 모두 대응표에 맞는 4,779행을 채택했다. 미매핑 2,024행은 분석에서 제외했다. 동일 상품·가명 작성자·시각·본문 중복 53행을 제거했다.

| 모델 | 중복 제거 후기 | 바람과 통화 키워드 후보 | 상대가 목소리를 들은 결과까지 명시 | 독립 작성자 |
|---|---:|---:|---:|---:|
| LinkBuds S | 283 | 2 | 0 | 0 |
| WF-1000XM4 | 3,339 | 32 | 3 | 3 |
| WF-C500 | 1,104 | 2 | 0 | 0 |
| 합계 | 4,726 | 36 | 3 | 3 |

[AI 예비 검토 결과](results/sony-screen.json)와 [후기 행별 판정 사유](../pilot/sony/screening.csv)를 분리했다. WF-1000XM4의 9,720,639행은 바람에 말이 끊겼다는 부정 사례다. 32,345,575행은 이동 차량 안, 37,289,251행은 바람 부는 해변에서 목소리를 들었다는 긍정 사례다. 구매 인증은 세 건 중 두 건이다. 세 사례 모두 보행 중 송화가 확인되지는 않는다. 바람 소리가 안 들렸다는 진술만으로 발화가 명료했다고 판정하지 않았다. 좁은 표현 규칙과 ASIN 범위 때문에 다른 후기까지 없다고 단정할 수 없다.

등록한 기준은 두 모델 이상에서 각각 두 명 이상의 상대 반응 근거다. 이번 예비 검토에서 한 모델만 충족했다. 미검출군에서 시드 42로 모델별 30건씩 추출한 90건은 추가 바람 관련 표현을 기계 검색했다. 일치한 3건은 착용자 소음, 차량 창문을 내린 경험, 자전거 재생 제어에 관한 내용이었다. 독립적인 사람의 원문 검토를 대체하지 않는다. 검토표 126건은 사람의 판정을 위해 비워 두었다. **P1의 독립 요청 비교와 고객 평가는 진행하지 않았다.** 같은 범위에서 성능 실험을 다시 열려면 미확인 변형·누락 표현 검토 등으로 두 번째 모델의 직접 근거를 확보해야 한다.

## 오류 분석과 개발용 재실행

[수정 전](results/sony-before.json)에는 하나의 리뷰에 풍경 소리(wind chime), 별도 문장의 걷기, 시끄러운 곳에서의 통화 실패가 등장해 WF-1000XM4의 바람·보행 요청을 부재로 표시했다. [수정 후](results/sony-after.json)에는 동일 문장 안에서 환경과 상대 반응을 연결한다. 8,535,567행의 오귀속이 사라졌고, 바람 속 송화 3건을 찾았지만 보행까지 충족한 후기는 없었다. 두 방법 모두 개발 12건에서 확인 불가를 반환했다. 일반 통화에서는 긍정과 부정의 공존 때문에 보수적으로 보류하기도 한다. 같은 사례로 표현 규칙을 수정했으므로 독립 시험 성능으로 해석하지 않는다. 이후 개선 후보는 서로 다른 문장에 걸쳐 있어도 동일 경험인지 확인하는 방법과 근거 충돌을 별도 상태로 설명하는 방법이다.

## 데이터 계보와 재현

현재 로컬에서는 추출이 끝났다. 아래 download와 extract 명령은 최초 구축용이다. 재실행할 때는 기존 runs/full의 채점표를 보존하고 추출 출력 폴더에 새 이름을 쓴다. ESCI 파일은 [표본 기록](../amazon_sample_findings.md)의 미러에서 받아 runs/raw/esci.parquet에 보관했다.

[고정 배포본](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/tree/2b6d039ed471f2ba5fd2acb718bf33b0a7e5598e/raw)에서 Electronics 메타데이터와 후기 원본을 받는다. [다운로더](../../pilot/sony/download.py)에 두 파일의 길이와 배포처 LFS SHA-256을 고정했다. 64MiB 단위로 재개하며 검증이 끝나야 .jsonl로 바꾼다. 실제 전수 실행은 --full만으로 승인되지 않는다. 추출 단계에서도 길이와 해시가 일치해야 manifest가 생성된다.

```sh
uv run --locked python -m pilot.sony.download runs/raw
uv run --locked python -m archive.pilot.sony.discover runs/raw/meta.jsonl runs/raw/reviews.jsonl > runs/sony-parents.csv 2> runs/sony-pairs.txt
uv run --locked python -m pilot.sony.extract runs/raw/meta.jsonl runs/raw/reviews.jsonl runs/full --full
uv run --locked python -m pilot.sony.audit runs/full
uv run --locked python -m archive.pilot.sony.screen runs/full
uv run --locked python -m archive.pilot.sony.queue runs/full > runs/full/windows.jsonl
uv run --locked python -m archive.pilot.sony.diagnose runs/full > runs/full/diagnostics.json
uv run --locked python -m archive.experiments.esci runs/raw/esci.parquet
```

[대응표](../../pilot/sony/models.csv)에는 원본에서 관측한 개별 ASIN과 parent ASIN을 함께 기록했다. 모델은 Sony 상품명과 제조사 모델 번호, 개별 ASIN별 외부 상품 기록을 대조했다. 색상 근거가 약하면 빈칸을 남겼다. 이번 분석은 기본 본체를 비교하기 위해 리퍼비시·묶음·액세서리 판매 페이지를 보류했다. LinkBuds S의 스마트폰 호환 문구는 액세서리 제외 사유에서 뺐다. 실데이터 전수 실행의 mentions.jsonl은 제목과 연결되는 parent 내 언급만 수집한다.

[ESCI 교집합](results/sony-esci.csv)은 제품 검색 등급이 있는 행을 보여준다. 확인된 7개 변형 중 2개에서 총 4행, 고유 질의 3개가 나왔고 모두 train이었다. 바람 속 송화 목적을 평가할 시험 질의는 없었다. 이 교집합으로 nDCG를 계산하지 않았다.

[개발용 시나리오](../pilot/sony/scenarios.jsonl)는 모델 3개에 일반 통화, 바람, 보행, 바람과 보행을 교차한 12건이다. 같은 모델의 네 변형은 한 원형으로 묶었다. 독립 요청 12건을 채웠다고 해석할 수 없다. 진단기는 후보 수와 근거 ID, 방법별 상태를 출력하고 사람이 판정한 정답 없이 성공률을 산출하지 않는다. 실험용 열람 자료 windows.jsonl은 문맥 일부만 보여 주므로 원문을 읽고 주석해야 한다.

## RQ2에서 입력 순서의 영향

```sh
uv run --locked python -m archive.experiments.order experiments/demo.json
```

[전수 순열 결과](results/order.json)에서 두 의존형 요청은 각각 720개 순서 중 672개에서 ID 전달로만 성공했고 48개에서는 양쪽 모두 성공했다. 차단 시 전역 후기 앞 두 건을 가져오므로 첫 두 상품이 원하는 조합일 확률은 1/15다. 이는 검색기 구현의 영향을 보여준다. 720개 순서를 독립 질의 720건으로 해석하지 않는다.

## RQ3에서 LlamaIndex 다중 소스 선택기

현재 [API 어댑터](../../experiments/llm.py)는 프로젝트 옆의 `../velopers-weekly/.env`에서 LLM_BASE_URL, LLM_MODEL, LLM_API_KEY만 읽는다. 다른 위치는 INTENTRAG_ENV_FILE로 지정한다. 환경변수 LLM_API_KEY가 있으면 파일과 섞지 않고 환경변수 세트를 사용한다. URL 생략 시 OpenAI 기본 주소를 사용한다. 키를 IntentRAG에 복사하지 않는다.

다음 명령은 선택기에 합성 요청과 도구 설명을 보내며 개발 4회·시험 6회에 API 요금이 발생할 수 있다. 새 출력 경로를 지정한다.

```sh
.venv/bin/python -m archive.experiments.multi experiments/demo.json runs/api-next
```

[API 보고서](results/api-multi.json) · [질의별 실행 기록](results/api-trace.jsonl)

gpt-6-luna의 시험 완수율은 5/6, 근거 충족률은 91.7%였다. 선택 오류는 없었다. 시험 입력 1,277토큰, 출력 359토큰, 계획 6회와 검색 10회다. 규칙 기반 IntentRAG는 검색 10회로 6/6을 완수했다. 저지연 두 상품을 찾는 요청에서 두 소스를 병렬 실행한 선택기는 상품 ID를 전달하지 못했다. 두 시스템의 실행 방식이 달라 모델 자체의 성능 차이로 해석할 수 없다. 동일한 합성 시험을 재사용했으며 paired bootstrap 완수율 차이의 95% 구간은 0~42.9%p다.

### 이전 Qwen 실험

[기존 결과](results/llm-multi.json)와 [로그](results/llm-trace.jsonl)는 [Qwen2.5-1.5B-Instruct 4bit](https://huggingface.co/mlx-community/Qwen2.5-1.5B-Instruct-4bit/tree/8b403126fc14f14cfc99bb4cfa72ecbc129ea677)를 Apple Silicon에서 실행한 기록이다. JSON 중괄호 이스케이프 문제를 수정하고 같은 질의를 재실행했다. 시험 5/6, 입력 1,445토큰, 출력 110토큰이었다. [이전 어댑터와 실패 로그](../selector-errors/)를 보존했고 로컬 가중치는 삭제했다.
