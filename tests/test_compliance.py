import pytest
from pydantic import ValidationError

from compliance import audit, nodes, rag, tools
from compliance.schemas import ComplianceReport, HSCode
from evaluate import run_pipeline

GOOD = dict(description="Cotton knitted t-shirts", shipper="Surat Textiles", consignee="Hudson Apparel",
            origin="India", destination="USA", value_usd=1000)


@pytest.fixture(autouse=True)
def temp_audit(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    monkeypatch.delenv("LLM_MODEL", raising=False)


def approve(state, **extra):
    return nodes.apply_decision(state, dict(officer="A Sharma", decision="approve", **extra))["report"]


def test_clear_shipment_waits_for_officer_then_approves():
    state = run_pipeline(GOOD)
    assert state["report"]["status"] == "pending_review"
    assert state["report"]["tariff"]["duty_usd"] == 165.0
    assert approve(state)["status"] == "approved"


def test_sanctions_fail_escalates_without_tariff_and_cannot_be_approved():
    state = run_pipeline({**GOOD, "destination": "Iran"})
    assert state["report"]["status"] == "escalated"
    assert state["report"]["tariff"] is None
    assert approve(state)["status"] == "on_hold"


@pytest.mark.parametrize("change", [
    {"consignee": "RED FALCON TRADING, L.L.C."},
    {"end_user": "Volkov Shipping"},
    {"destination": "Atlantis"},
    {"description": "pumps for re-export to Iran"},
    {"origin": "DPRK"},
])
def test_screening_catches_evasions(change):
    assert run_pipeline({**GOOD, **change})["report"]["status"] == "escalated"


def test_screening_failure_fails_closed(monkeypatch):
    def broken(*_):
        raise RuntimeError("server down")
    monkeypatch.setattr(nodes, "call_tool", broken)
    result = nodes.sanctions_check({"report_id": "x", "shipment": {**GOOD, "end_user": ""}})
    assert result["sanctions"]["status"] == "failed"


def test_missing_input_runs_no_checks():
    report = run_pipeline({**GOOD, "value_usd": 0})["report"]
    assert report["status"] == "needs_info" and report["sanctions"]["status"] == "not_run"


def test_unclassifiable_goods_ask_for_information():
    assert run_pipeline({**GOOD, "description": "assorted stuff"})["report"]["status"] == "needs_info"


def test_officer_cannot_approve_an_uncited_code():
    assert approve(run_pipeline(GOOD), hs_code="999999")["status"] == "on_hold"


def test_citation_is_enforced():
    with pytest.raises(ValidationError):
        HSCode(code="610910", description="x", citation="Section XI, Chapter 85, Heading 8517", score=0.5)


def test_every_catalog_code_has_a_valid_citation():
    for row in tools.hs_catalog().values():
        HSCode(code=row["code"], description=row["description"], citation=tools.citation_for(row), score=1)


def test_disclaimer_cannot_be_removed():
    report = run_pipeline(GOOD)["report"]
    with pytest.raises(ValidationError):
        ComplianceReport(**{**report, "disclaimer": ""})


def test_audit_log_detects_tampering():
    run_pipeline(GOOD)
    assert audit.verify()
    path = audit.log_path()
    path.write_text(path.read_text().replace("Surat", "Other"))
    assert not audit.verify()


def test_guides_are_retrievable():
    assert "sanctions.md" in rag.search_guides("potential match on a listed party")[0]["reference"]
