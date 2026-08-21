from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any


def check_news_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    titles = []
    for idx, item in enumerate(items):
        title = str(item.get("title", "")).strip()
        if not title:
            issues.append(issue("missing_headline", 0.20, "downgrade", {"index": idx}))
        titles.append(normalize_title(title))
        published_at = str(item.get("published_at") or item.get("published") or "")
        if not published_at:
            issues.append(issue("missing_publish_time", 0.10, "downgrade", {"index": idx}))
        elif not parse_time(published_at):
            issues.append(issue("invalid_publish_time", 0.15, "downgrade", {"index": idx}))
    duplicate_count = sum(count - 1 for count in Counter(titles).values() if count > 1)
    if duplicate_count >= 3:
        issues.append(issue("duplicate_headline_storm", 0.25, "downgrade", {"duplicates": duplicate_count}))
    return issues


def normalize_title(title: str) -> str:
    cleaned = "".join(ch for ch in title.lower() if ch.isalnum() or ch.isspace())
    return " ".join(cleaned.split())


def parse_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def issue(name: str, penalty: float, action: str, details: dict[str, Any]) -> dict[str, Any]:
    return {"issue": name, "penalty": str(penalty), "action": action, "details": details}
