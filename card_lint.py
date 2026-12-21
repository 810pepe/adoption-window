#!/usr/bin/env python3
"""Card lint for a Muse adoption-window space.

Stops only mechanically decidable rule violations before cards are added.
Judgement calls (applicability, author billboard weight) stay with the collector.

Usage:
  python3 card_lint.py batch1.json [batch2.json ...] [--existing existing_ids.txt]
                     [--likes-min N] [--bookmarks-min N] [--excluded excluded_handles.txt]
Thresholds belong to the space settings; the collector passes them as arguments
(defaults 20/5). The excluded-handles file lists one @handle per line: authors
whose posts must not be carded as the primary source (trace the original instead).
If --excluded is given but unreadable or empty, lint stops (fail-closed).
Exit codes: 0 = clean / 1 = violations / 2 = unreadable input.
"""
import json
import re
import sys
from pathlib import Path

# Boilerplate that must not be written on cards (absence reports, generic caveats).
FORBIDDEN_PHRASES = [
    "再現報告はなし",
    "再現報告は確認できていない",
    "自分の環境では未確認",
    "検証材料なし",
]
# Display-name / profile signboards that exclude a card regardless of content.
SIGNBOARD_PATTERNS = [r"脱サラ", r"(サイド)?FIRE"]
REQUIRED = ["postId", "postUrl", "title", "authorName", "authorHandle",
            "postedAt", "likes", "bookmarks", "content", "merits", "demerits"]


def load_excluded(path):
    text = Path(path).read_text(encoding="utf-8")
    handles = {h.lower() for h in re.findall(r"@([A-Za-z0-9_]+)", text)}
    if not handles:
        raise RuntimeError(f"no handles extracted from {path}")
    return handles


def load_cards(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("cards"), list):
        return data["cards"]
    if isinstance(data, list):
        return data
    raise ValueError(f"{path}: no cards array")


def main(argv):
    existing, files, excluded = set(), [], set()
    likes_min, bookmarks_min = 20, 5
    i = 0
    while i < len(argv):
        if argv[i] == "--existing":
            existing = {ln.strip() for ln in Path(argv[i + 1]).read_text().splitlines() if ln.strip()}
            i += 2
        elif argv[i] == "--likes-min":
            likes_min = int(argv[i + 1]); i += 2
        elif argv[i] == "--bookmarks-min":
            bookmarks_min = int(argv[i + 1]); i += 2
        elif argv[i] == "--excluded":
            try:
                excluded = load_excluded(argv[i + 1])
            except Exception as e:
                print(f"NG excluded list unreadable, stopping: {e}", file=sys.stderr)
                return 2
            i += 2
        else:
            files.append(argv[i]); i += 1
    if not files:
        print("usage: card_lint.py batch.json [...] [--existing ids.txt]", file=sys.stderr)
        return 2

    problems, seen, total = [], {}, 0
    for f in files:
        try:
            cards = load_cards(f)
        except Exception as e:
            print(f"NG {e}", file=sys.stderr)
            return 2
        for c in cards:
            total += 1
            label = f"{f} postId={c.get('postId', '?')} @{c.get('authorHandle', '?')}"
            for k in REQUIRED:
                if k not in c or c[k] in ("", None):
                    problems.append(f"{label}: required field {k} is empty")
            pid = str(c.get("postId", ""))
            if pid in seen:
                problems.append(f"{label}: duplicate postId (same as {seen[pid]})")
            seen[pid] = label
            if pid in existing:
                problems.append(f"{label}: postId already carded")
            url = str(c.get("postUrl", ""))
            if pid and pid not in url:
                problems.append(f"{label}: postUrl lacks postId: {url}")
            handle = str(c.get("authorHandle", "")).lstrip("@")
            if handle and f"/{handle.lower()}/" not in url.lower():
                problems.append(f"{label}: postUrl handle != authorHandle: {url}")
            if handle.lower() in excluded:
                problems.append(f"{label}: excluded primary author (card the original or drop)")
            if isinstance(c.get("likes"), (int, float)) and c["likes"] < likes_min:
                problems.append(f"{label}: likes {c['likes']} < {likes_min}")
            if isinstance(c.get("bookmarks"), (int, float)) and c["bookmarks"] < bookmarks_min:
                problems.append(f"{label}: bookmarks {c['bookmarks']} < {bookmarks_min}")
            for field in ("authorName", "authorProfile"):
                v = str(c.get(field, ""))
                if any(re.search(p, v) for p in SIGNBOARD_PATTERNS):
                    problems.append(f"{label}: {field} carries an excluded signboard")
            for field in ("content", "merits", "demerits"):
                v = str(c.get(field, ""))
                for phrase in FORBIDDEN_PHRASES:
                    if phrase in v:
                        problems.append(f"{label}: {field} contains forbidden boilerplate '{phrase}'")
            if c.get("merits") and len(str(c["merits"]).strip()) < 20:
                problems.append(f"{label}: merits too short (element-tech mapping likely missing)")

    if problems:
        print(f"NG {len(problems)} problems / {total} cards")
        for p in problems:
            print(" -", p)
        return 1
    print(f"OK {total} cards, no mechanically decidable violations")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
