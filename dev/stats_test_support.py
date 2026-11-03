"""Known tiny fixture for aggregation checks, never inserted into cw1_vinyl."""
from datetime import datetime, timezone
from bson import ObjectId


def known_releases():
    def comment(number, day, flag=None):
        result = {"_id": ObjectId(f"{100 + number:024x}"), "text": "[TEST] Aggregation fixture",
                  "created_at": datetime(2026, 1, day, tzinfo=timezone.utc)}
        if flag is not None:
            result["is_demo"] = flag
        return result
    def track(number, comments):
        return {"_id": ObjectId(f"{50 + number:024x}"), "title": "Fixture track", "order": number,
                "position": str(number), "comments": comments}
    def release(number, title, genres, country, year, tracks):
        return {"_id": ObjectId(f"{number:024x}"), "title": title, "artists": [{"name": "Fixture Artist"}],
                "genres": genres, "styles": [], "country": country, "year": year, "tracks": tracks}
    invalid_flag = comment(7, 6, 0)
    invalid_flag["created_at"] = "not-a-date"  # Must not become the latest BSON date.
    return [
        release(1, "Alpha", ["Rock", "Jazz", "Rock", None, ""], "UK", 2000,
                [track(1, [comment(1, 1, True), comment(2, 2, False)]), track(2, [comment(3, 3, False)])]),
        release(2, "Beta", ["Rock"], "US", None, [track(3, [comment(4, 4, True), comment(5, 5, True)])]),
        release(3, "Gamma", [], "UK", 2001, []),
        release(4, "Delta", ["Jazz"], "UK", 2000, [track(4, [comment(6, 6), invalid_flag])]),
        release(5, "Epsilon", ["Rock", "Blues"], "UK", 2002, [track(5, [comment(8, 7, False), comment(9, 8, True)])]),
    ]
