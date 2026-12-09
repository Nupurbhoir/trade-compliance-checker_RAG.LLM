"""Run the 10-shipment eval set through the workflow steps (via the real MCP server)."""
import json
import os
import tempfile
from pathlib import Path

os.environ.setdefault("AUDIT_LOG", str(Path(tempfile.mkdtemp()) / "eval_audit.jsonl"))

from compliance import nodes  # noqa: E402

FIELDS = ["description", "shipper", "consignee", "origin", "destination", "value_usd"]


def run_pipeline(raw: dict) -> dict:
    """Same order and routing as compliance/graph.py, stopping before officer review."""
    state = {"raw_input": raw}
    state.update(nodes.parse_shipment(state))
    if nodes.after_parse(state) == "suggest_hs_codes":
        state.update(nodes.suggest_hs_codes(state))
        state.update(nodes.sanctions_check(state))
        branch = nodes.after_sanctions(state)
        state.update(getattr(nodes, branch)(state))
    state.update(nodes.draft_report(state))
    return state


def main() -> None:
    cases = json.loads(Path(__file__).with_name("eval").joinpath("shipments.json").read_text(encoding="utf-8"))
    top1 = top3 = screening = 0
    for case in cases:
        report = run_pipeline({k: case[k] for k in FIELDS})["report"]
        codes = [c["code"] for c in report["hs_codes"]]
        hit1 = codes[:1] == [case["expected_hs"]]
        top1 += hit1
        top3 += case["expected_hs"] in codes
        ok = report["sanctions"]["status"] == case["expected_sanctions"]
        screening += ok
        print(f"{case['id']:>2}  expected {case['expected_hs']}  got {codes[0] if codes else '------'}  "
              f"{'OK  ' if hit1 else 'MISS'}  sanctions {report['sanctions']['status']:<6} "
              f"{'OK' if ok else 'MISS'}  -> {report['status']}")
    n = len(cases)
    print(f"\nHS top-1: {top1}/{n}   HS top-3: {top3}/{n}   Sanctions status: {screening}/{n}")


if __name__ == "__main__":
    main()
