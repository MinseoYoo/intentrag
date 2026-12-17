"""Read official attributes directly and compare like-for-like conditions."""


class Catalog:
    def __init__(self, products, facts):
        self.products = products
        self.facts = facts

    def lookup(self, product, criterion):
        found = []
        for row in self.facts:
            if row["product_id"] != product or criterion.attribute not in row.get(
                "facts", {}
            ):
                continue
            # The frozen Sony snapshot records earbud specifications. Case
            # specifications can be supplied in separate, component-tagged rows.
            if row.get("component", "earbuds") != getattr(criterion, "component", "earbuds"):
                continue
            raw = row["facts"][criterion.attribute]
            condition = criterion.operating_condition
            # Preserve old plans that already used an exact catalogue key.
            if condition is None and getattr(criterion, "condition", None) in {
                "noise_canceling_on",
                "noise_canceling_off",
                "ambient_on",
                "ambient_off",
            }:
                condition = getattr(criterion, "condition", None)
            if isinstance(raw, dict):
                if condition:
                    value = raw.get(condition)
                else:
                    # Pilot policy: compare maximum published call duration.
                    value = max(raw.values(), default=None)
                if value is None:
                    continue
            else:
                value = raw
            found.append((value, row["source_id"]))
        values = [v for v, _ in found]
        if not values or any(v != values[0] for v in values):
            return {"value": None, "sources": [], "status": "unknown"}
        return {"value": values[0], "sources": [s for _, s in found], "status": "known"}

    def judge(self, criterion):
        values = {pid: self.lookup(pid, criterion) for pid in self.products}
        judgments = {}
        for pid, row in values.items():
            if row["status"] == "unknown":
                verdict = "unknown"
            else:
                value = row["value"]
                target = criterion.value
                if criterion.attribute == "bluetooth_version":
                    value = tuple(map(int, value.split(".")))
                    target = tuple(map(int, target.split(".")))
                if criterion.attribute == "bluetooth_profiles":
                    met = target.strip().upper() in {profile.upper() for profile in value}
                elif criterion.operator == "eq":
                    met = value == target
                elif criterion.operator == "ge":
                    met = value >= target
                else:
                    met = value <= target
                verdict = "met" if met else "violated"
            judgments[pid] = {
                **row,
                "verdict": verdict,
                "comparison_complete": all(
                    r["status"] == "known" for r in values.values()
                ),
            }
        return judgments

    def rank(self, eligible, ranking):
        values = {pid: self.lookup(pid, ranking) for pid in eligible}
        known = [pid for pid in eligible if values[pid]["status"] == "known"]
        # Only already-eligible products participate in the ranking objective.
        known.sort(
            key=lambda pid: values[pid]["value"],
            reverse=ranking.direction == "descending",
        )
        unknown = [pid for pid in eligible if values[pid]["status"] != "known"]
        return known + unknown, values, not unknown
