"""Compare the actual public Postman payload with the packaged API reference.

Example IDs/timestamps and variable sample bindings can differ between genuine
runs. The operation names, verbs, descriptions, bodies and headers must agree.
This uses only the anonymously accessible published API, not a paid run export.
"""
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import markdown
import requests

ROOT = Path(__file__).resolve().parents[1]


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def normalized_html(html):
    parser = PlainHTML()
    parser.feed(html)
    return re.sub(r"\s+", "", " ".join(parser.parts))


def verify_published(url, source):
    match = re.fullmatch(r"https://documenter\.getpostman\.com/view/(\d+)/([A-Za-z0-9]+)", url)
    if not match:
        raise ValueError("Expected public documenter URL")
    owner, published = match.groups()
    endpoint = f"https://documenter.gw.postman.com/api/collections/{owner}/{published}?segregateAuth=true&versionTag=latest"
    response = requests.get(endpoint, timeout=40)
    response.raise_for_status()
    actual = response.json()
    expected = json.loads(source.read_text(encoding="utf-8"))
    variables = {v["key"]: str(v.get("value", "")) for v in actual.get("variable", [])}
    def bind(value):
        return re.sub(r"\{\{([^{}]+)\}\}", lambda m: variables.get(m.group(1), m.group(0)), value)
    public = {item["name"]: item for item in actual["item"]}
    if set(public) != {item["name"] for item in expected["item"]}:
        raise ValueError("Published and packaged operation sets differ")
    for item in expected["item"]:
        remote = public[item["name"]]
        if item["request"]["method"] != remote["request"]["method"]:
            raise ValueError("Published verb differs: " + item["name"])
        local_description = markdown.markdown(item["request"]["description"], extensions=["tables"])
        if normalized_html(local_description) != normalized_html(remote["request"]["description"]):
            raise ValueError("Published description differs: " + item["name"])
        local_body = item["request"].get("body", {}).get("raw", "")
        remote_body = remote["request"].get("body", {}).get("raw", "")
        if bind(local_body) != remote_body:
            raise ValueError("Published request body differs: " + item["name"])
        local_headers = [(h["key"].lower(), bind(h["value"])) for h in item["request"].get("header", []) if not h.get("disabled")]
        remote_headers = [(h["key"].lower(), h["value"]) for h in remote["request"].get("header", []) if not h.get("disabled")]
        if local_headers != remote_headers:
            raise ValueError("Published request headers differ: " + item["name"])
    destination = ROOT / "dev/cw1_review/published_reference_source.json"
    destination.write_text(json.dumps(actual, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"operations_checked": len(public), "descriptions_bodies_headers_match": True,
            "public_payload": str(destination.relative_to(ROOT)), "public_endpoint": endpoint,
            "sample_note": "Packaged reference pre-fills public read IDs from actual responses. Published page may leave these variables unbound; the PDF includes a labelled ID-binding appendix. Saved examples can originate from different real regression runs."}


if __name__ == "__main__":
    url = (ROOT / "dev/cw1_review/public_postman_url.txt").read_text(encoding="utf-8-sig").strip()
    print(json.dumps(verify_published(url, ROOT / "postman/COM661_Vinyl_API_Documentation.postman_collection.json"), indent=2))
