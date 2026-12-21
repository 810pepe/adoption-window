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
import argparse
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
# "on fire" (idiom) is not a signboard; other case variants of FIRE are.
SIGNBOARD_PATTERNS = [re.compile(r"脱サラ"), re.compile(r"(サイド)?(?<!on )FIRE", re.IGNORECASE)]
REQUIRED = ["postId", "postUrl", "title", "authorName", "authorHandle",
            "postedAt", "likes", "bookmarks", "content", "merits", "demerits", "authorProfile"]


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


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def main(argv):
    ap = argparse.ArgumentParser(description="Card lint for a Muse adoption-window space.")
    ap.add_argument("files", nargs="+", help="batch JSON file(s)")
    ap.add_argument("--existing", help="file of already-carded postIds, one per line")
    ap.add_argument("--likes-min", type=int, default=20)
    ap.add_argument("--bookmarks-min", type=int, default=5)
    ap.add_argument("--excluded", help="file of excluded @handles, one per line")
    args = ap.parse_args(argv)
    files, likes_min, bookmarks_min = args.files, args.likes_min, args.bookmarks_min
    existing, excluded = set(), set()
    if args.existing:
        try:
            existing = {ln.strip() for ln in Path(args.existing).read_text(encoding="utf-8").splitlines() if ln.strip()}
        except Exception as e:
            print(f"NG existing list unreadable, stopping: {e}", file=sys.stderr)
            return 2
    if args.excluded:
        try:
            excluded = load_excluded(args.excluded)
        except Exception as e:
            print(f"NG excluded list unreadable, stopping: {e}", file=sys.stderr)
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
            for field, minimum in (("likes", likes_min), ("bookmarks", bookmarks_min)):
                v = c.get(field)
                if not is_number(v):
                    problems.append(f"{label}: {field} is not a number: {v!r}")
                elif v < minimum:
                    problems.append(f"{label}: {field} {v} < {minimum}")
            for field in ("authorName", "authorProfile"):
                v = str(c.get(field, ""))
                if any(p.search(v) for p in SIGNBOARD_PATTERNS):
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
