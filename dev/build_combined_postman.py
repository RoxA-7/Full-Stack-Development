# -*- coding: utf-8 -*-
"""Build ONE Postman collection from the four per-stage collections.

Why: the API documentation printout and the Runner evidence are simpler and
match normal practice when there is a single collection. Postman can only
publish docs for one collection at a time, so four collections meant four
runs, four publishes and four printouts.

The four stage generators (build_read_postman.py, build_auth_postman.py,
build_write_postman.py, build_statistics_postman.py) are left untouched and
still produce the per-stage files; this script only combines their output.

Request names gain a stage prefix ("01 Read ...", "01 Auth ...") so a request
stays identifiable once the four stages sit in one flat Runner list. No
request refers to another by name (verified), so renaming is safe, and each
request keeps its own test script.

Usage:
    python dev/build_combined_postman.py
Writes:
    postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTMAN = ROOT / "postman"

# Execution order and folder/prefix labels.
STAGES = [
    ("read_stage", "1. Read Queries (public)", "Read"),
    ("auth_stage", "2. Authentication", "Auth"),
    ("write_stage", "3. Protected CRUD", "CRUD"),
    ("statistics_stage", "4. Statistics (public)", "Stats"),
]

# Variables seeded with documentation samples (kept in sync with
# dev/populate_doc_samples.py) so published docs do not render blanks.
DOC_SAMPLES = {
    "created_release_id": "PASTE_AFTER_CREATE",
    "created_track_id": "PASTE_AFTER_CREATE",
    "created_comment_id": "PASTE_AFTER_CREATE",
    "cascade_comment_id": "PASTE_AFTER_CREATE",
    "run_username": "postman_run_user",
    "owner_username": "postman_owner_user",
    "other_username": "postman_other_user",
    "run_id": "run-0001",
    "admin_token": "PASTE_AFTER_LOGIN",
    "user_token": "PASTE_AFTER_LOGIN",
    "second_token": "PASTE_AFTER_LOGIN",
    "owner_token": "PASTE_AFTER_LOGIN",
    "other_token": "PASTE_AFTER_LOGIN",
    "genre_query": "Electronic",
    "title_query": "Stockholm",
    "stats_genre_query": "Hip Hop",
    "stats_first_genre": "Electronic",
    "stats_filtered_total": "500",
    "first_page_ids": "captured-at-runtime",
    "seed_release_total": "captured-at-runtime",
    "stats_release_total": "captured-at-runtime",
}
SECRET_KEYS = {"admin_password", "run_password"}


def load(stem: str) -> dict:
    path = POSTMAN / f"{stem}.postman_collection.json"
    if not path.exists():
        raise SystemExit(f"missing source collection: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def relabel(items: list, prefix: str) -> int:
    """Prefix every request name with its stage so the flat list stays readable."""
    count = 0

    def walk(nodes):
        nonlocal count
        for node in nodes:
            if "item" in node:
                walk(node["item"])
            else:
                name = node.get("name", "")
                if not name.startswith(prefix + " "):
                    node["name"] = f"{prefix} {name}"
                count += 1

    walk(items)
    return count


def main() -> int:
    folders = []
    variables: dict[str, dict] = {}
    variable_order: list[str] = []
    total = 0

    for stem, folder_name, prefix in STAGES:
        data = load(stem)
        items = data.get("item", [])
        n = relabel(items, prefix)
        total += n

        description = data.get("info", {}).get("description", "")
        folder = {"name": folder_name, "description": description, "item": items}
        # Collection-level assertions in each stage must remain active after merging.
        # Folder events preserve their original execution scope in the combined suite.
        if data.get("event"):
            folder["event"] = data["event"]
        folders.append(folder)

        for var in data.get("variable", []):
            key = var.get("key")
            if key and key not in variables:
                variables[key] = dict(var)
                variable_order.append(key)

        print(f"   {stem:<26} -> {folder_name:<28} {n:>2} requests")

    # Normalise runtime variables. These are always overwritten (not just when
    # empty) so a stale value copied from a stage collection cannot survive
    # into the published docs - e.g. a release total captured at an older
    # dataset size. Values captured at run time supersede these immediately.
    filled = 0
    for key in variable_order:
        current = variables[key].get("value")
        if key in SECRET_KEYS:
            new = "PASTE_PASSWORD_HERE"
        elif key in DOC_SAMPLES:
            new = DOC_SAMPLES[key]
        else:
            continue
        if current != new:
            variables[key]["value"] = new
            filled += 1

    if "base_url" in variables:
        variables["base_url"]["value"] = "http://127.0.0.1:5002"

    combined = {
        "info": {
            "name": "COM661 Vinyl Record Discussion API",
            "description": (
                "All four test stages for the COM661 Vinyl Record Discussion API in a single "
                "collection: public reads/recommendations, authentication, protected CRUD and aggregation "
                "statistics. Run the folders in order (1 -> 4); later requests reuse IDs and "
                "tokens captured by earlier ones. Stage 3 needs an environment supplying "
                "admin_username/admin_password. Requests 3.x create and then delete their own "
                "test release, so the seeded corpus is left untouched."
            ),
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": folders,
        "variable": [variables[key] for key in variable_order],
    }

    out = POSTMAN / "COM661_Vinyl_Record_Discussion_API.postman_collection.json"
    out.write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")

    # Enrich the resulting collection without changing request scripts or order.
    from document_postman import enrich_file
    enrich_file(out)

    # Drop stale combined files under earlier names so two copies cannot diverge.
    for legacy in POSTMAN.glob("combined*.postman_collection.json"):
        legacy.unlink()
        print(f"   removed stale {legacy.relative_to(ROOT)}")
    for legacy in POSTMAN.glob("*Full_Test_Suite*.postman_collection.json"):
        legacy.unlink()
        print(f"   removed stale {legacy.relative_to(ROOT)}")

    print()
    print(f"   requests total : {total}")
    print(f"   folders        : {len(folders)}")
    print(f"   variables      : {len(variable_order)} ({filled} seeded with sample values)")
    print(f"   written        : {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
