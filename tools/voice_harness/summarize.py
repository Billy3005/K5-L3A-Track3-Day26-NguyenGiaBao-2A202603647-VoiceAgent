"""In bảng từng lượt từ một transcript JSONL: STT nghe được, tool đã gọi, bot trả lời, latency.

    python tools/voice_harness/summarize.py logs/transcript-<session>.jsonl [--session session.json]

Dùng để điền docs/EVALUATION.md từ log thật. ``--session`` (file của run_session.mjs) thêm cột
latency đo phía trình duyệt (từ lúc phát xong câu hỏi đến khi nghe tiếng bot).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def turns(rows: list[dict]) -> list[dict]:
    out: list[dict] = []
    cur: dict | None = None
    for r in rows:
        if r.get("role") == "user":
            cur = {"user": r["text"], "tools": [], "bot": [], "latency": None, "interrupted": False}
            out.append(cur)
        elif cur is None:
            continue
        elif r.get("event") == "tool_result":
            if r.get("name") == "search_knowledge":
                top = r.get("top") or "-"
                cur["tools"].append(f"search({r.get('found')}, {top}, {r.get('score')})")
            else:
                cur["tools"].append(f"renewal(next_year={r.get('next_year')})")
        elif r.get("event") == "latency" and cur["latency"] is None:
            cur["latency"] = r["latency_s"]
        elif r.get("role") == "assistant":
            cur["bot"].append(r["text"])
            cur["interrupted"] |= bool(r.get("interrupted"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--session")
    args = ap.parse_args()
    rows = [
        json.loads(line)
        for line in Path(args.transcript).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    client = []
    if args.session:
        steps = json.loads(Path(args.session).read_text(encoding="utf-8"))["steps"]
        client = [(s["id"], s.get("clientLatency")) for s in steps]
    print("| # | id | STT nghe được | tool | bot trả lời | server s | client s |")
    print("| --- | --- | --- | --- | --- | ---: | ---: |")
    for i, t in enumerate(turns(rows)):
        cid, clat = client[i] if i < len(client) else ("", None)
        bot = " / ".join(t["bot"]) + (" [interrupted]" if t["interrupted"] else "")
        print(
            f"| {i + 1} | {cid} | {t['user']} | {'; '.join(t['tools']) or '-'} | {bot} | "
            f"{t['latency'] if t['latency'] is not None else '-'} | {clat if clat else '-'} |"
        )


if __name__ == "__main__":
    main()
