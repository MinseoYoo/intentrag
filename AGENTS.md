# IntentRAG project instructions

## Product north star

The end product is a conversational product-discovery experience embedded in a brand's official online store. It replaces the conventional search box with one natural-language input so a shopper can express a goal or question in their own words and discover suitable products in the first response. The Python review-retrieval library currently in this repository is a research prototype/component, not the end product definition.

The primary product goal is robust first responses to new purchase requests that do not name a product. The shopper can describe their situation, desired outcome, and constraints in everyday language. Infer the purchase purpose, discover candidates within the brand catalog, and assess whether the evidence supports the recommendation for that situation.

## Agreed scope

- Phase 1 covers product search, recommendation, and product-information questions. Each submitted message is an independent request; do not assume or require conversational state across turns.
- A response may combine sections. For example, a request for a recommendation among products matching filters may show recommendations first and then the complete matching list. Do not force every request into one mutually exclusive intent label.
- The initial domain is wireless earbuds. The pilot catalog is Sony WF-1000XM4, WF-C500, and LinkBuds S (WF-LS900N). Public release is undecided pending customer evaluation.
- Phase 2 may add official-store policy questions such as returns. Do not expand Phase 1 to policies without an explicit plan change.
- A conversational interface is a product hypothesis. Do not treat customer preference for it as established until user research tests it.

## Response and evidence policy

- Preserve the shopper's requested product scope. Enforce known must-have conditions for both matches and alternatives.
- If no product satisfies the request, state that first. Show nearby alternatives separately and identify which condition differs.
- An alternative may have an unknown attribute only when the response clearly marks what is verified and what remains uncertain. Unknown is not false.
- For product-information answers, distinguish manufacturer-confirmed facts from buyer-reported experiences. Attach each material claim to its product and source.
- For recommendations, explain the interpreted purpose and give a product-specific reason supported by evidence. A manufacturer feature claim is not proof of performance in a more specific environment unless that environment is documented.
- The pilot call example defaults an underspecified "good calls" request to outgoing voice clarity. If the user requires wind performance while walking, do not promote a general call-noise or microphone feature to confirmed wind evidence. The ordering in this example is case-specific; there are no agreed universal spec/review weights or review-count thresholds.

## Evaluation policy

- Use previously unseen requests without product names as the primary end-to-end evaluation. Keep scenario families separate across development and evaluation. Include paraphrases that preserve the purchase purpose and contrast cases that change a condition or intended outcome.
- Let each system discover its own candidates from the same fixed catalog and evidence collection. Use supplied product IDs only in diagnostic experiments. Report named-product lookup, explicit filters, and component metrics separately from the primary result.
- Define eligible products, must-have conditions, required evidence, and expected source types before inspecting system results. Do not infer that no suitable product exists only because the system failed to retrieve one.
- Recommendation success means at least one product in the first recommendation group satisfies the shopper's original purpose. It may be second in that group. A product that looks appealing but misses the purpose is not a success.
- When no eligible product exists, evaluate correct no-match handling and whether alternatives preserve must-have conditions. When evidence is insufficient, evaluate transparent uncertainty, source attribution, and separation of alternatives from confirmed recommendations.
- Report the eligible-product, no-eligible-product, and insufficient-evidence cases separately. Evaluate list search for omissions and violations, and information answers for factual accuracy and attribution. Ranking, latency, and cost are diagnostic measures.
- Compare against the existing search-box experience only in a separate user study if the question is whether the product reduces filter-entry burden.

## Research and implementation boundaries

- The primary product question is when a new natural-language request without a product name receives a first response that fulfills the shopper's original purchase purpose.
- The proposed subquestions examine (1) which requests meet or miss the goal, (2) how evidence requirements change with purpose and environment, and (3) whether explicit request-specific evidence requirements improve goal fulfillment and uncertainty handling.
- Product rules for must-have constraints, claim-to-product attribution, source type, and uncertainty are independent of the retrieval/search framework. Keep their contracts explicit and adapt any external framework at a boundary.
- Intent classifiers, RAG, routers, agents, SDKs, multi-turn planning, and deployment format are undecided. Do not present one as an agreed product requirement or choose it before an experiment answers a product question.
- Research references such as PSCon may inform task decomposition, schemas, and evaluation methods; their multi-turn interaction policies do not override the independent-request Phase 1 scope.
- Treat `data/prototype-v1/` as seed data only. Its draft scenarios and AI-assisted review references are not human-validated gold labels. Preserve their provenance and unknown states; do not use them to claim customer preference or product ranking quality.

When a proposed plan, implementation, or evaluation conflicts with these agreements, surface the conflict and explain its effect before proceeding with the conflicting change. Update this file only when the product owner changes an agreement.
