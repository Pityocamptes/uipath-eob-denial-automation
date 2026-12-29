"""Compare what the robots saved with the agent's answer keys. Only works for the 14 sample PDFs.

    python check_run.py
    python check_run.py --agent FOLDER    # if eob-denial-agent isn't next to this repo

Checks what Document Understanding read (robot_data/extracted) and what WorkDenials decided
(robot_data/results). Prints a summary and writes robot_data/run_check.csv.
Uses only what comes with Python.
"""
import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = ["claim_number", "patient_name", "member_id", "provider"]
MONEY = ["billed", "allowed", "paid", "patient_owes"]


def rows(path: Path) -> list:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def same(name: str, got: str, wanted: str) -> bool:
    if name in MONEY:
        return abs(float(got or 0) - float(wanted or 0)) < 0.005
    return " ".join(str(got).lower().split()) == " ".join(wanted.lower().split())


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", type=Path, default=ROOT.parent / "eob-denial-agent")
    agent = parser.parse_args().agent
    claims = {r["file"]: r for r in rows(agent / "answer_key.csv")}
    lines = {(r["file"], r["line"]): r for r in rows(agent / "answer_key_lines.csv")}
    key = {(r["file"], r["line"]): r for r in rows(agent / "denial_test_lines.csv")}

    # What Document Understanding read
    checked, wrong, read = Counter(), [], {}
    for file, claim in claims.items():
        path = ROOT / "robot_data" / "extracted" / f"{file}.json"
        if not path.exists():
            wrong.append(f"{file}: not read")
            continue
        saved = load(path)
        for name in HEADER:
            checked["header"] += 1
            if not same(name, saved["claim"].get(name, ""), claim[name]):
                wrong.append(f"{file} {name}: read {saved['claim'].get(name)}, key says {claim[name]}")
        for line in saved["lines"]:
            ref = (file, str(line["line"]))
            read[ref] = line
            if ref not in lines:
                wrong.append(f"{file}|{line['line']}: not in the answer key")
                continue
            for name in ["code", "description", "reason_codes", *MONEY]:
                checked["line"] += 1
                if not same(name, line.get(name, ""), lines[ref][name]):
                    wrong.append(f"{file}|{line['line']} {name}: read {line.get(name)}, key says {lines[ref][name]}")
    print(f"PDFs: {sum(ref[1] == '1' for ref in read)} of {len(claims)} read, {len(read)} of {len(lines)} lines found")
    print(f"Fields: {checked['header']} header and {checked['line']} line fields checked, {len(wrong)} differences")
    for problem in wrong:
        print(f"  {problem}")
    print(f"Billed total: ${sum(float(l['billed']) for l in read.values()):,.2f}, "
          f"key says ${sum(float(r['billed']) for r in lines.values()):,.2f}")

    # What WorkDenials decided
    counts, table, finished = Counter(), [], []
    for ref in lines:
        path = ROOT / "robot_data" / "results" / f"{ref[0]}_line_{ref[1]}.json"
        if not path.exists():
            counts["no result"] += 1
            continue
        result, expected = load(path), key[ref]
        person = result["status"] == "business_exception"
        action = "human" if person else result.get("action") or result["status"]
        verdict = ("correct" if action in expected["acceptable_actions"].split("|")
                   else "safe miss" if action == "human" else "WRONG")
        note = result.get("note_body", "")
        when = datetime.fromtimestamp(path.stat().st_mtime)
        finished.append(when)
        counts.update([verdict, "person" if person else "worked", *(["note"] if note else []),
                       *(["flagged"] if result.get("review") == "flagged" else []),
                       *(["model"] if result.get("decided_by") == "model" else [])])
        table.append({"line": "|".join(ref), "code": expected["reason_codes"], "action": action,
                      "expected": expected["expected_action"], "verdict": verdict,
                      "decided_by": result.get("decided_by", ""), "review": result.get("review", ""),
                      "seconds": result.get("seconds", ""), "finished": when.strftime("%Y-%m-%d %H:%M:%S"),
                      "reason": result.get("reason") or result.get("error", ""), "note": note})
    print(f"\nLines worked: {len(table)} of {len(lines)}, {counts['no result']} with no saved result")
    print(f"Actions: {counts['correct']} correct, {counts['safe miss']} safe miss, {counts['WRONG']} wrong")
    print(f"{counts['worked']} worked, {counts['person']} to a person, {counts['note']} notes, "
          f"{counts['flagged']} flagged, {counts['model']} decided by the model")
    for row in table:
        if row["verdict"] != "correct":
            print(f"  [{row['verdict']}] {row['line']}: got {row['action']}, expected {row['expected']}")
    if table:
        last = [when for when in finished if when.date() == max(finished).date()]
        print(f"Results saved on {max(finished):%Y-%m-%d}: {len(last)}, from {min(last):%H:%M:%S} to {max(last):%H:%M:%S}")
        out = ROOT / "robot_data" / "run_check.csv"
        with out.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
        print(f"Every line is in {out}")


if __name__ == "__main__":
    main()
