"""The workflow steps. Each takes the state dict and returns the keys it changes."""
import uuid

from pydantic import ValidationError

from compliance import audit, llm, rag
from compliance.mcp_client import call_tool
from compliance.schemas import ComplianceReport, HSCode, OfficerDecision, SanctionsResult, Shipment

LOW_CONFIDENCE = 0.25


def parse_shipment(state: dict) -> dict:
    report_id = state.get("report_id") or uuid.uuid4().hex[:10]
    audit.record(report_id, "received", {"input": state["raw_input"]})
    try:
        shipment = Shipment(**state["raw_input"])
    except ValidationError as exc:
        errors = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        audit.record(report_id, "invalid_input", {"errors": errors})
        return {"report_id": report_id, "errors": errors}
    return {"report_id": report_id, "shipment": shipment.model_dump(), "errors": []}


def suggest_hs_codes(state: dict) -> dict:
    description = state["shipment"]["description"]
    candidates = call_tool("hs_code_lookup", {"description": description, "top_k": 3})["candidates"]
    if candidates and llm.enabled():
        try:
            candidates = llm.rerank(description, candidates)
        except Exception as exc:  # the LLM is optional; keep retrieval order and say so
            audit.record(state["report_id"], "llm_error", {"step": "rerank", "error": str(exc)})
    candidates = [HSCode(**c).model_dump() for c in candidates]  # citation enforcement
    audit.record(state["report_id"], "hs_codes_suggested", {"candidates": candidates})
    return {"hs_codes": candidates}


def sanctions_check(state: dict) -> dict:
    s = state["shipment"]
    try:
        result = call_tool("sanctions_check", {
            "parties": [s["shipper"], s["consignee"], s["end_user"]],
            "countries": [s["origin"], s["destination"]],
            "description": s["description"],
        })
    except Exception as exc:  # fail closed: no screening means no progress
        result = {"status": "failed", "hits": [f"Screening could not run: {exc}"]}
    result = SanctionsResult(**result).model_dump()
    audit.record(state["report_id"], "sanctions_checked", result)
    return {"sanctions": result}


def after_parse(state: dict) -> str:
    return "draft_report" if state["errors"] else "suggest_hs_codes"


def after_sanctions(state: dict) -> str:
    return "tariff_calculation" if state["sanctions"]["status"] == "clear" else "escalate"


def escalate(state: dict) -> dict:
    audit.record(state["report_id"], "escalated", {"hits": state["sanctions"]["hits"]})
    return {"escalated": True}


def _tariff(shipment: dict, code: str) -> dict:
    return call_tool("tariff_lookup", {"hs_code": code, "destination": shipment["destination"],
                                       "value_usd": shipment["value_usd"]})


def tariff_calculation(state: dict) -> dict:
    if state["sanctions"]["status"] != "clear":
        raise RuntimeError("guardrail: tariff calculation blocked, sanctions not clear")
    if not state["hs_codes"]:
        return {"tariff": None, "tariff_note": "No HS code found, so no tariff was calculated."}
    result = _tariff(state["shipment"], state["hs_codes"][0]["code"])
    audit.record(state["report_id"], "tariff_calculated", result)
    return {"tariff": result.get("tariff"), "tariff_note": result.get("reason", "")}


def draft_report(state: dict) -> dict:
    codes = state.get("hs_codes", [])
    sanctions = state.get("sanctions") or {"status": "not_run"}
    references = []
    if state.get("errors"):
        status = "needs_info"
        summary = "The shipment input is incomplete, so no checks were run."
        actions = [f"Provide a valid value for {e}" for e in state["errors"]]
    elif state.get("escalated"):
        status = "escalated"
        summary = "Sanctions screening failed. Processing stopped and the shipment is escalated."
        actions = ["Do NOT ship or clear this consignment."] + [f"Investigate: {h}" for h in sanctions["hits"]]
        references = rag.search_guides("what to do on a sanctions match")
    else:
        status = "pending_review"
        actions = ["Confirm the HS code against the official schedule.",
                   "Check licences, rules of origin and any anti-dumping duty."]
        if not codes:
            status = "needs_info"
            actions = ["Add material, function and specifications to the goods description."]
        elif codes[0]["score"] < LOW_CONFIDENCE or (len(codes) > 1 and codes[0]["score"] - codes[1]["score"] < 0.05):
            actions.insert(0, "LOW CONFIDENCE classification: compare all candidate codes carefully.")
        if state.get("tariff_note"):
            actions.append(state["tariff_note"])
        top = f"Suggested HS code {codes[0]['code']} ({codes[0]['description']})." if codes else "No HS code could be suggested."
        summary = f"Sanctions screening clear. {top} Awaiting compliance officer review."
        references = rag.search_guides("general rules classification and limits of tariff estimate")

    report = ComplianceReport(
        report_id=state["report_id"], status=status, shipment=state.get("shipment"), hs_codes=codes,
        selected_hs_code=codes[0]["code"] if codes else None, sanctions=sanctions,
        tariff=state.get("tariff"), summary=summary, action_items=actions,
        guide_references=[r["reference"] for r in references],
    )
    if status == "pending_review" and llm.enabled():
        try:
            report.summary = llm.summarise(report.model_dump(include={"hs_codes", "tariff", "action_items"}))
        except Exception as exc:
            audit.record(state["report_id"], "llm_error", {"step": "summary", "error": str(exc)})
    audit.record(report.report_id, "report_drafted", report.model_dump())
    return {"report": report.model_dump()}


def apply_decision(state: dict, decision: dict) -> dict:
    """Apply the officer's decision. Invalid approvals are refused and the case is held."""
    report = ComplianceReport(**state["report"]).model_dump()
    officer = OfficerDecision(**decision)
    new_status = {"approve": "approved", "reject": "rejected", "hold": "on_hold"}[officer.decision]
    refusal = ""
    if officer.decision == "approve":
        code = officer.hs_code or report["selected_hs_code"]
        if report["status"] != "pending_review" or report["sanctions"]["status"] != "clear":
            refusal = "Approval refused: only a sanctions-clear report pending review can be approved."
        elif code not in [c["code"] for c in report["hs_codes"]]:
            refusal = "Approval refused: HS code must be one of the cited candidates."
        else:
            result = _tariff(report["shipment"], code)
            if result["found"]:
                report["selected_hs_code"], report["tariff"] = code, result["tariff"]
            else:
                refusal = f"Approval refused: {result['reason']}"
    if refusal:
        new_status = "on_hold"
        report["action_items"].append(refusal)
    report["status"] = new_status
    report["officer_decision"] = officer.model_dump()
    report = ComplianceReport(**report).model_dump()
    audit.record(report["report_id"], "officer_decision",
                 {"decision": officer.model_dump(), "final_status": new_status, "refusal": refusal})
    return {"report": report}
