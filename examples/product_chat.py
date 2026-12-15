"""Run a single product comparison with synthetic data and a fixed plan."""

import json

from intentrag import IntentRAG, ReviewIndex

QUERY = "WF-C500과 LinkBuds S의 착용감을 비교하고 연결 안정성은 멀티포인트 모델만 보여 줘."


def main():
    # Fictional reviews and a minimal catalog for demonstrating the interface.
    catalog = {
        "WF-C500": {"first_available": "September 29, 2021", "multipoint_fields": []},
        "WF-LS900N": {
            "first_available": "October 25, 2022",
            "multipoint_fields": ["Multipoint"],
        },
    }
    reviews = [
        {
            "model": "WF-C500",
            "rid": "demo-1",
            "line": 1,
            "text": "Comfortable to wear for hours.",
        },
        {
            "model": "WF-LS900N",
            "rid": "demo-2",
            "line": 2,
            "text": "Comfortable all day, though Bluetooth sometimes disconnects.",
        },
    ]

    def demo_planner(_prompt: str) -> str:
        return json.dumps(
            {
                "rules": ["multipoint"],
                "aspects": ["comfort", "connection"],
                "edges": [["multipoint", "connection"]],
            }
        )

    engine = IntentRAG(index=ReviewIndex(catalog, reviews), complete=demo_planner)
    response = engine.query(QUERY)
    print(QUERY)
    print(response)
    for number, source in enumerate(response.source_nodes, start=1):
        print(f"[{number}] {source.node.node_id} · {source.node.metadata['aspect']}")


if __name__ == "__main__":
    main()
