"""Check named requests in the current recording guide without changing anything."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dev.collection_identity import COLLECTION, DISPLAY_NAME
from dev.document_postman import walk


def main():
    collection = json.loads(COLLECTION.read_text(encoding='utf-8-sig'))
    guide = next(ROOT.glob('CW1_*录视频指导.md')).read_text(encoding='utf-8')
    names = {item['name'] for item in walk(collection['item'])}
    references = set(re.findall(r'`((?:Read|Auth|CRUD|Stats) \d{2}[a-z]? [^`\n]{2,80})`', guide))
    missing = sorted(reference for reference in references if reference not in names)
    assert collection['info']['name'] == DISPLAY_NAME
    assert len(names) == 94
    print('Collection:', DISPLAY_NAME)
    print('Requests:', len(names), '| named guide references:', len(references))
    for name in missing:
        print('Unknown request reference:', name)
    if missing:
        raise SystemExit(1)
    print('Current recording-guide request references match.')


if __name__ == '__main__':
    main()
