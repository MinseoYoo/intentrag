# IntentRAG 논문 읽기 순서

[연구 로드맵](../archive/plans/research_roadmap.md) · [기존 논문 개요](IntentRAG-Overview.md) · [Amazon 세 편 상세 노트](../archive/references/amazon_retrieval_research.md)

**첫 주에는 1~3번을 읽고 후기 판정표와 질의 예시를 작성한다.** 경로 비교 설계를 시작할 때 4~5번을 읽는다. 아래 적용 과제는 IntentRAG에서 검증할 제안이다.

## 먼저 읽을 다섯 편

### 1. 후기 안에 답이 있는가

Dzendzik 외, 2019 · [Is It Dish Washer Safe? Automatically Answering “Yes/No” Questions Using Customer Reviews](https://aclanthology.org/N19-3001/)

Amazon 질문과 후기 400개 사례를 사람이 분석한 부분부터 읽는다. 후기에서 직접 답을 찾은 경우가 3분의 1을 조금 넘었다. 이 비율을 Sony 표본에 적용할 수는 없다. 첫 집계표에서 직접 답변, 관련 언급만 있음, 관련 없음으로 구분하고 부정 답변도 직접 근거로 세어 본다.

### 2. 요청을 어떤 필드로 나눌 것인가

Luo 외, SIGIR 2023 · [Implicit Query Parsing for Product Search](https://www.amazon.science/publications/implicit-query-parsing-for-product-search)

명시 속성과 암묵 속성의 정의, 고객 행동과 지식 그래프를 활용하는 방식을 읽는다. “통화가 잘 되는”에서 송화를 기본 해석한 경우와 “상대가 내 말을 잘 듣는”에서 송화를 명시한 경우를 대조한다. 각 속성에 원문 구절과 추정 여부를 기록한다. 내부 행동 로그가 필요한 부분은 재현 범위에서 제외한다.

### 3. 응답의 어느 상품에서 어떤 근거가 틀렸는가

Lyu 외, Findings of EMNLP 2026 · [PACEShop](https://aclanthology.org/2026.findings-emnlp.2121/)

결함 구성과 표 4의 전체 판정·세부 진단을 구분해 읽는다. [기존 노트](../archive/references/amazon_retrieval_research.md)의 상품별 판정 예를 참고해 모델 혼동, 환경 불일치, 송수화 반전, 확인 불가를 각각 한 건씩 만든다. 두 평가자가 같은 구절과 상품을 오류 위치로 지목하는지 확인한다. 인위적으로 구성한 결함의 빈도를 실제 사용자 오류율로 해석하지 않는다.

### 4. 경로를 바꿀 가치가 있는가

Jeong 외, NAACL 2024 · [Adaptive-RAG](https://aclanthology.org/2024.naacl-long.389/)

전략별 수행 결과로 복잡도 라벨을 만드는 과정과 정확도·효율 비교를 읽는다. E1용으로 요청을 행, 경로를 열로 두고 각 칸에 성공 여부와 호출 수를 기록한다. 여러 경로가 동시에 성공할 수 있다. 질문 복잡도와 상품 ID 의존성은 별도로 기록한다.

### 5. 앞선 검색 결과가 언제 필요한가

Trivedi 외, ACL 2023 · [Interleaving Retrieval with Chain-of-Thought Reasoning for Knowledge-Intensive Multi-Step Questions](https://aclanthology.org/2023.acl-long.557/)

IRCoT에서 중간 결과로 다음 검색을 구성하는 절차와 반복 검색 비교를 읽는다. E3에서는 전달 대상을 구조화된 상품 ID로 좁힌다. 같은 두 소스를 쓰는 상품 지정형과 후보 탐색형을 한 쌍 만들고, ID 전달을 차단했을 때 달라져야 하는 도구 인자를 적는다.

## 구현 문제가 생길 때 읽을 두 편

| 읽을 시점 | 논문 | 확인할 내용 |
|---|---|---|
| 가격이나 선호를 반영해도 적격 상품이 후보에 없을 때 | Zhu 외, IJCNLP–AACL 2025 · [Hint-Augmented Re-ranking](https://aclanthology.org/2025.ijcnlp-short.19/) | 비교 속성·대체 검색어를 후보 생성과 재순위화 어디에 넣었는지 추적한다. 상위 N개 밖의 상품을 복구할 수 있는지 B·D·C 실험으로 분리한다. |
| 검색기 자체의 전문화가 필요할 때 | Lee 외, 2024 · [RouterRetriever](https://arxiv.org/abs/2409.02685) | 범용 임베딩과 분야별 전문가 선택을 비교한다. 같은 검색기에서 소스와 순서를 바꾸는 E2와 구분해 후속 비교군 채택 여부를 정한다. |

논문별 기록은 ‘저자가 비교한 두 조건 / 사용한 정답과 분모 / 우리 실험에서 바꿀 변수 하나 / 그대로 적용할 수 없는 가정’ 네 항목으로 남긴다.
