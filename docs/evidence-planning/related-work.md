# Related Work Review

조사일 2026-12-15. 논문·학회 공식 페이지와 가능한 원문을 열어 확인했다. 아래 ‘검증 질문’은 명시하지 않은 경우 논문의 실험을 바탕으로 재구성한 질문이며 저자의 RQ를 직접 인용한 것이 아니다. 수치 우열을 다른 데이터로 전이하지 않는다. 공식 구현은 공개 링크/README 확인과 코드 실행 재현을 구분한다. 이번에는 외부 저장소 설치·실험 재현을 실행하지 않았다.

## 1. Adaptive-RAG

Jeong et al., **Adaptive-RAG: Learning to Adapt Retrieval-Augmented Large Language Models through Question Complexity**, NAACL 2024. [원문 §3–4](https://aclanthology.org/2024.naacl-long.389.pdf), [공식 구현 확인](https://github.com/starsuzi/Adaptive-RAG).

문제: 쉬운 질문의 과도한 반복과 어려운 질문의 불충분한 검색. 작은 분류기가 no/single/iterative retrieval 중 경로를 고른다. 실행 성패 등을 이용해 복잡도 학습 라벨을 구성한다. 상태는 경로 선택과 반복 QA의 중간 결과다. 검증 질문은 질문 복잡도별 경로 선택이 정확도와 계산량을 개선하는가다. IntentRAG는 단순 요청의 반복 회피 원리를 가져올 수 있다. 입력 복잡도별 라우팅은 이미 존재하므로 차별점이 아니다. 구매 요구별 근거 상태와 범위 보존은 별도 검증 대상이다.

## 2. IRCoT

Trivedi et al., **Interleaving Retrieval with Chain-of-Thought Reasoning for Knowledge-Intensive Multi-Step Questions**, ACL 2023. [논문 페이지](https://aclanthology.org/2023.acl-long.557/), [공식 구현 확인](https://github.com/stonybrooknlp/ircot). PDF 직접 열기는 실패했으며 논문 공식 초록과 저자 저장소로 확인했다.

문제: 다중 홉의 다음 검색에는 이전 추론 결과가 필요하다. 중간 추론과 문서 검색을 번갈아 진행한다. 상태는 축적된 문서와 추론이다. 검증 질문은 검색과 추론의 상호 갱신이 일괄 검색보다 multi-hop QA를 개선하는가다. 선행 정보로 다음 검색을 제한하는 원리를 재사용할 수 있다. ‘반복한다’거나 ‘선행 결과를 전달한다’는 주장만으로 새 기여가 되지 않는다. 여기서는 상품×요구의 공식 반증과 경험 불확실성을 명시 정책으로 다룬다.

## 3. FLARE

Jiang et al., **Active Retrieval Augmented Generation**, EMNLP 2023. [원문 §3](https://aclanthology.org/2023.emnlp-main.495.pdf), [공식 구현 확인](https://github.com/jzbjyb/FLARE).

문제: 긴 답변은 처음 검색한 문서만으로 충분하지 않다. 다음 문장을 예상하고 낮은 토큰 확률을 감지하면 해당 내용으로 조회해 재생성한다. 상태는 생성된 문맥과 다음 문장이다. 검증 질문은 생성 중 선택적 검색이 지식 집약적 생성의 사실성을 개선하는가다. 필요한 경우만 재조회하는 원리는 적용 가능하다. 다만 토큰 확률을 구매 조건의 근거 충족 확률로 취급하지 않는다. 이번 설계는 생성 문장의 자신감보다 요청별 요구 cell을 행동 단위로 삼는다.

## 4. Self-RAG

Asai et al., **Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection**, ICLR 2024. [원문 §3](https://proceedings.iclr.cc/paper_files/paper/2024/file/25f7be9694d7b32d5cc670927b8091e1-Paper-Conference.pdf), [공식 구현 확인](https://github.com/AkariAsai/self-rag).

문제: 무조건 검색과 무관한 문서가 출력 품질을 해친다. reflection token을 학습해 검색 필요·관련성·지지·유용성을 생성과 함께 판단한다. 상태는 세그먼트별 문서와 reflection 점수다. 검증 질문은 선택적 검색과 자기 비평이 사실성·인용 품질을 개선하는가다. 관련성과 지지를 나누는 점은 직접 적용할 수 있다. 이번 프로토타입은 특수 토큰을 학습하지 않고, 의미 판정과 루프 제어를 별도 포트·결정론 정책으로 분리한다. 이것이 더 좋다는 주장은 아직 없다.

## 5. PlanRAG

Lee et al., **PlanRAG: A Plan-then-Retrieval Augmented Generation for Generative Large Language Models as Decision Makers**, NAACL 2024. [원문 §4–5](https://aclanthology.org/2024.naacl-long.364.pdf), [공식 구현 확인](https://github.com/myeon9h/PlanRAG).

문제: 규칙과 데이터베이스를 이용한 의사결정에는 계획이 필요하다. 먼저 분석 계획을 만들고 SQL/Cypher 조회 결과로 추가 조회·재계획을 결정한다. 상태는 현재 계획과 실행 결과다. 검증 질문은 DQA 의사결정에서 계획과 재계획의 추가 효과가 있는가다. 계획 후 검색과 결과 기반 수정은 이미 이 논문의 핵심이다. IntentRAG의 후보 차이는 구매 요구의 범위, 반증과 부족·충돌의 구분, 결정론 예산과 적격 정책의 결합이다. 도메인 적용만으로 일반적 신규성을 주장하지 않는다.

## 6. Plan*RAG

Verma et al., **Plan*RAG: Efficient Test-Time Planning for Retrieval Augmented Generation**, arXiv:2410.20753, 2024 제출·2025 v2. [원문 §4–5](https://arxiv.org/html/2410.20753v2). 학회 게재 및 공식 실행 가능한 구현은 이번 확인 범위에서 확정하지 못했다.

문제: 컨텍스트 내부 추론 계획이 끊기거나 실행을 놓친다. 원자 하위 질의를 외부 DAG에 두고 부모 답을 후속 질의에 대입한다. 상태는 DAG와 노드 결과다. 검증 질문은 다중 홉 정확도, DAG 깊이, 표적 검색 및 계획 품질의 효과다. DAG·중간 결과 전달·병렬화 가능성은 선행 아이디어다. 이번 `after`는 준비 여부만 통제하고 부모 답 템플릿 대입을 구현하지 않는다. 따라서 Plan*RAG보다 표현력이 높다고도 주장하지 않는다.

## 7. 일반 Query Decomposition

Ammann et al., **Question Decomposition for Retrieval-Augmented Generation**, ACL Student Research Workshop 2025. [원문 §2–5](https://aclanthology.org/2025.acl-srw.32.pdf). [논문 기재 코드](https://github.com/Wecoreator/qd_rag)는 확인했으나 저장소 본문 열기에 실패했다. 실행 재현은 미완이다.

문제: 여러 문서에 흩어진 사실을 단일 질의로 회수하기 어렵다. 원문·하위 질의의 후보 풀을 합치고 재순위화한다. 상태는 하위 질의와 병합 문서 목록이며 구매 적격 판정표는 아니다. 검증 질문은 분해와 재순위화가 MultiHop-RAG/HotpotQA 검색·QA를 개선하는가다. 강한 평면 비교군으로 채택해야 한다. 범위·필수성을 포함한 구조화가 이 비교군보다 필요하다는 것은 별도 검증해야 한다. 현재 `Discovery.decompose`는 개념적 이식이며 원 논문 완전 재현이 아니다.

## 8. Hint-Augmented Re-ranking

Zhu et al., **Hint-Augmented Re-ranking: Efficient Product Search using LLM-Based Query Decomposition**, IJCNLP–AACL 2025. [원문](https://aclanthology.org/2025.ijcnlp-short.19.pdf). 공식 공개 실행 코드는 이번 조사에서 확인하지 못했다.

문제: ‘가장 좋은’ 같은 최상급 검색에는 숨은 비교 속성이 있다. LLM이 attribute–value hint를 만들고 랭커에 전달하며 경량 모델로 해석을 이전한다. 상태는 힌트와 후보 랭킹이다. 검증 질문은 최상급 의도 해석이 제품 순위를 개선하고 직접 LLM reranking의 지연을 줄일 수 있는가다. 암묵 구매 의도·구조화 힌트는 이미 선행된다. 이번 연구는 조건의 적용 대상, 필수와 선호, 경험 근거의 확인 여부를 보존하는 효과를 따로 평가해야 한다.

## 9. Sufficient Context

Joren et al., **Sufficient Context: A New Lens on Retrieval Augmented Generation Systems**, ICLR 2025. [공식 출처](https://research.google/pubs/sufficient-context-a-new-lens-on-retrieval-augmented-generation-systems-2/). 공식 코드 검증은 미완이다.

문제: 오답이 검색 문맥 부족 때문인지 모델 활용 실패 때문인지 구분하기 어렵다. 문맥 충분성 분류로 오류를 층화하고 보류 정책을 분석한다. 상태는 주어진 문맥이 답하기 충분한지다. 검증 질문은 충분성으로 검색/생성 오류를 설명하고 선택적 응답을 개선할 수 있는가다. IntentRAG의 oracle-context 진단과 부족 상태 평가에 적용한다. `INSUFFICIENT`라는 필드만 만들면 충분성 분류가 정확해진다는 뜻은 아니다. 인용문 존재 검사는 의미적 충분성 검증을 대신하지 않는다.

## 10. Budgeted Query Decomposition

Petcu et al., **Query Decomposition for RAG: Balancing Exploration-Exploitation**, EACL 2026. [원문 §1–3](https://aclanthology.org/2026.eacl-long.322.pdf). [논문이 제시한 익명 코드 위치](https://anonymous.4open.science/r/query-decomposition-bandits-2A0D)는 확인했으며 코드 내용·실행은 미검증이다.

문제: 하위 질의마다 고정 깊이로 검색하면 예산이 낭비된다. 질의를 bandit arm으로 두고 문서 관련도 관측마다 효용 믿음을 갱신해 탐색/활용한다. 상태는 arm별 posterior와 남은 예산이다. 명시 RQ는 bandit 전략·하위 문서 선택의 생성 효과·계층 분해 활용이다. 이 논문은 ‘결과 기반 하위 질의 예산 배분’에 직접 겹친다. 이번 휴리스틱을 정보이득 최적화라고 포장하지 않는다. 가능한 차이는 관련도 보상 대신 상품 적격 판단에 필요한 근거 상태를 사용한다는 점이며 검증 전 가설이다.

## 11. 비용이 있는 근거 선택

Wu et al., **When Knowledge Is Not Free: Cost-Aware Evidence Selection in Retrieval-Augmented Generation**, Findings of EMNLP 2026. [원문 §1–3](https://aclanthology.org/2026.findings-emnlp.413.pdf). 공식 공개 실행 코드는 이번 조사에서 확정하지 못했다.

문제: 접근 비용이 서로 다른 증거를 예산 아래 선택해야 한다. 근거 접근 tier를 정의하고 정적 greedy/knapsack/중복 억제와 agent 제어를 비교한다. 상태는 획득 문서·접근 비용·잔여 예산이다. 검증 질문은 비싼 근거와 큰 예산이 실제로 품질에 도움이 되는가다. 단일 정적 선택기의 보편적 우위가 없음을 보고한다. 여기의 접근 마찰 비용과 우리 API 토큰·검색 호출 비용은 다르다. 따라서 초기 cost=1/3을 실측 화폐 비용이라고 부르지 않고 별도 측정한다.

## 12. 간단한 Adaptive-k

Taguchi et al., **Efficient Context Selection for Long-Context QA: No Tuning, No Iteration, Just Adaptive-k**, EMNLP 2025. [원문 §1–3](https://aclanthology.org/2025.emnlp-main.1017.pdf). 공식 구현 내용 확인은 미완이다.

문제: 고정 K는 필요한 문서를 놓치거나 불필요하게 토큰을 쓴다. 유사도 순서에서 큰 간격을 이용해 한 차례 검색의 문서 수를 결정한다. 상태는 정렬된 점수다. 검증 질문은 반복 추론 없이 factoid/aggregation QA의 문맥 크기를 적응시킬 수 있는가다. 복잡한 D보다 단순 B+적응 K가 충분할 가능성을 비교할 근거다. 이 방법은 근거 의미의 충족을 직접 판단하지 않지만 낮은 계획 비용이라는 강점이 있다.

## 13. 암묵 제품 질의 파싱

Luo et al., **Implicit Query Parsing for Product Search**, SIGIR 2023. [저자 기관 출처](https://www.amazon.science/publications/implicit-query-parsing-for-product-search). 공식 실행 코드는 이번 확인 범위에서 확정하지 못했다.

문제: 질의에 직접 쓰이지 않은 상품 속성을 찾기 어렵다. 지식 구조와 고객 행동을 활용해 암묵 속성을 파싱한다. 상태는 해석된 속성이다. 검증 질문은 암묵 파싱이 제품 검색에 유효한가다. 원문과 추정의 구분은 가져오되 비공개 행동 로그를 가진 원 방법과 동등 재현을 주장하지 않는다. IntentRAG는 추정 조건을 필수 필터로 자동 승격하지 않는 응답 정책과 그 비용을 검증한다.

## 14. 후기의 답변 가능성

Dzendzik et al., **Is It Dish Washer Safe? Automatically Answering “Yes/No” Questions Using Customer Reviews**, NAACL Student Research Workshop 2019. [공식 논문 출처](https://aclanthology.org/N19-3001/). 공식 구현 내용 확인은 미완이다.

문제: 고객 질문의 답이 후기에 직접 존재하는지부터 불확실하다. 후기 기반 yes/no 답변 가능성과 질문·리뷰 자료를 분석한다. 상태는 질문에 대한 가용 후기 근거다. 검증 질문은 후기에서 명확한 답을 얻을 수 있는가다. 정보 부재를 부정 답으로 치환하지 않아야 한다는 동기를 제공한다. 다른 도메인의 답변 가능 비율을 Sony 표본의 기준으로 사용하지 않는다.

## Conversational product search와 constraint-aware recommendation의 경계

Pu와 Chen의 **Evaluating product search and recommender systems for E-commerce environments**, Electronic Commerce Research 2008은 example critiquing의 사용자 연구를 다룬다. [기관 기록](https://graphsearch.epfl.ch/en/publication/a2fe60be-4a78-4e51-aa1b-5376cf1658e6)과 원문 링크를 확인했으나 PDF 본문 접근은 실패했다. 이번 설계의 알고리즘 근거로 원문 세부사항을 인용하지 않는다. 방법 수준으로는 제시 상품에 대한 비판을 선호 제약으로 갱신하는 대화형 탐색이며, 검증 대상은 과제 수행·결정 정확도·확신이다. 다중 턴 선호 학습은 현재 독립 첫 요청 범위 밖이다. 사용자의 자연어 제약을 적격 집합과 선호 순위로 분리하는 원리는 이번 설계와 공유하며 **제약 기반 추천 자체를 새 기여로 주장하지 않는다**. 필요하다면 독립 사용자 연구를 별도 승인 후 수행한다.

## 조사 결론과 검증 한계

고려한 대안은 복잡도 분류, 생성 확률 트리거, 학습된 reflection, LLM 재계획, DAG, 평면 분해·재순위화, bandit, 단일 패스 K 선택이다. 선택은 이들을 재현했다고 주장하지 않는 작은 typed-state 실행기다. 선택 이유는 제품별 적격·근거·비용의 관측 가능한 효과를 먼저 분리하기 위해서다. 학술적 차별성은 ‘구매 요구별 적용 범위와 근거 상태가, 강한 일반 계획/분해 기준선보다 불충분한 확신을 줄이는가’로 한정해 검증한다. 최신 논문 포함 조사는 비포괄적이며 코드 미확인 항목은 향후 비교군 재현 완료 조건으로 남긴다.
