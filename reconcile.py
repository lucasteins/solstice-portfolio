#!/usr/bin/env python3
"""Deterministic CSV reconciliation for two exports sharing a row key."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

CENT = Decimal("0.01")


def parse_money(value):
    s = (value or "").strip().replace(",", "").replace("$", "")
    if not s:
        return None
    try:
        return Decimal(s).quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return "INVALID"


def load_rows(path, key_col, amount_cols):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    groups = defaultdict(list)
    for idx, row in enumerate(rows, start=2):
        key = (row.get(key_col) or "").strip()
        groups[key].append((idx, row))
    dup_keys = {k for k, items in groups.items() if k and len(items) > 1}
    blank_key_rows = [idx for k, items in groups.items() if not k for idx, _ in items]
    return rows, groups, dup_keys, blank_key_rows


def money_diffs(group, amount_cols):
    issues = {}
    for col in amount_cols:
        vals = {parse_money(row.get(col)) for _, row in group}
        if vals != set(list(vals)[:1]) and len(vals) > 1:
            issues[col] = sorted((str(v) for v in vals))
    return issues


def reconcile(left_path, right_path, key_col, amount_cols, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    left_rows, lg, ldups, lblanks = load_rows(left_path, key_col, amount_cols)
    right_rows, rg, rdups, rblanks = load_rows(right_path, key_col, amount_cols)
    exceptions = []
    matched_keys = []
    for key in sorted(set(lg) | set(rg)):
        if not key:
            continue
        lgroup, rgroup = lg.get(key, []), rg.get(key, [])
        if not lgroup:
            exceptions.append({"key": key, "issue": "missing_in_left", "detail": f"{len(rgroup)} row(s) only in right"})
            continue
        if not rgroup:
            exceptions.append({"key": key, "issue": "missing_in_right", "detail": f"{len(lgroup)} row(s) only in left"})
            continue
        diffs = money_diffs(lgroup + rgroup, amount_cols)
        if len(lgroup) != len(rgroup):
            exceptions.append({"key": key, "issue": "row_count_mismatch", "detail": f"left={len(lgroup)} right={len(rgroup)}"})
        if diffs:
            for col, vals in diffs.items():
                exceptions.append({"key": key, "issue": f"amount_diff:{col}", "detail": " | ".join(vals)})
        if not diffs and len(lgroup) == len(rgroup) and len(lgroup) == 1:
            matched_keys.append(key)
    for key in sorted(ldups | rdups):
        where = []
        if key in ldups:
            where.append("left")
        if key in rdups:
            where.append("right")
        exceptions.append({"key": key, "issue": "duplicate_key", "detail": "duplicate in " + " and ".join(where)})
    for src, blanks in (("left", lblanks), ("right", rblanks)):
        for line_no in blanks:
            exceptions.append({"key": f"{src}:line:{line_no}", "issue": "blank_key", "detail": f"blank {key_col} on CSV line {line_no}"})

    cols = list(left_rows[0].keys()) if left_rows else [key_col]
    clean_rows = []
    excluded = {e["key"] for e in exceptions}
    for row in left_rows:
        k = (row.get(key_col) or "").strip()
        if k and k in matched_keys:
            clean_rows.append(row)

    with open(out / "reconciled.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(clean_rows)
    with open(out / "exceptions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["key", "issue", "detail"])
        w.writeheader()
        w.writerows(exceptions)

    summary = {
        "left_rows": len(left_rows),
        "right_rows": len(right_rows),
        "clean_matched_keys": len(matched_keys),
        "exception_rows": len(exceptions),
        "exception_counts": dict(sorted(Counter(e["issue"].split(":")[0] for e in exceptions).items())),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    md = [
        "# Reconciliation summary",
        "",
        f"- Left rows: {summary['left_rows']}",
        f"- Right rows: {summary['right_rows']}",
        f"- Unambiguous matched keys written to `reconciled.csv`: {summary['clean_matched_keys']}",
        f"- Exception records written to `exceptions.csv`: {summary['exception_rows']}",
        "",
        "Rows with duplicates, missing counterparts, blank keys or amount differences are never silently dropped: they stay out of `reconciled.csv` and are listed in `exceptions.csv`.",
        "",
    ]
    (out / "summary.md").write_text("\n".join(md), encoding="utf-8")
    return summary


def main():
    p = argparse.ArgumentParser(description="Reconcile two CSV exports by a shared key.")
    p.add_argument("--left", required=True)
    p.add_argument("--right", required=True)
    p.add_argument("--key", default="id")
    p.add_argument("--amount-cols", default="amount")
    p.add_argument("--out-dir", default="out")
    a = p.parse_args()
    cols = [c.strip() for c in a.amount_cols.split(",") if c.strip()]
    print(json.dumps(reconcile(a.left, a.right, a.key, cols, a.out_dir), indent=2))


if __name__ == "__main__":
    main()
