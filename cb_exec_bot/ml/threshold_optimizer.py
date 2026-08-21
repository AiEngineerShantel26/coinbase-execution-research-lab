from __future__ import annotations


def choose_threshold(rows: list[dict], *, metric: str = "realized_R") -> dict:
    best = {"threshold": 0.5, "score": float("-inf")}
    for step in range(40, 81, 5):
        threshold = step / 100
        selected = [row for row in rows if float(row.get("p_win", 0) or 0) >= threshold]
        if not selected:
            continue
        score = sum(float(row.get(metric, 0) or 0) for row in selected) / len(selected)
        if score > best["score"]:
            best = {"threshold": threshold, "score": round(score, 4), "sample_count": len(selected)}
    return best
