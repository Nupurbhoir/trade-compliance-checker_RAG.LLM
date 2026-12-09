"""Streamlit UI: shipment input, officer review, report browser, audit trail."""
import json
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from langgraph.types import Command

from compliance import audit, llm
from compliance.graph import build_graph
from compliance.schemas import DISCLAIMER

load_dotenv()
REPORTS = Path("reports")
REPORTS.mkdir(exist_ok=True)

st.set_page_config(page_title="Trade Compliance Checker", layout="wide")


@st.cache_resource
def graph():
    return build_graph()


def save(report: dict):
    (REPORTS / f"{report['report_id']}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def show(report: dict):
    st.subheader(f"Report {report['report_id']} : {report['status'].upper()}")
    if report["status"] == "escalated":
        st.error("SANCTIONS CHECK FAILED. Mandatory escalation. Do not ship.")
    st.write(report["summary"])
    if report["hs_codes"]:
        st.markdown("**HS code candidates**")
        st.table(report["hs_codes"])
    st.markdown("**Sanctions screening**")
    st.json(report["sanctions"])
    if report["tariff"]:
        st.markdown("**Tariff estimate**")
        st.table([report["tariff"]])
    st.markdown("**Officer action items**")
    for item in report["action_items"]:
        st.markdown(f"- {item}")
    if report["guide_references"]:
        st.caption("Guide references: " + "; ".join(report["guide_references"]))
    st.warning(report["disclaimer"])


st.title("Flexport style Trade Compliance Checker")
st.caption(DISCLAIMER)
new_tab, browse_tab, audit_tab, ask_tab = st.tabs(["New shipment", "Report browser", "Audit trail", "Ask the agent"])

with new_tab:
    with st.form("shipment"):
        description = st.text_area("Goods description", "Cotton knitted t-shirts for men")
        left, right = st.columns(2)
        shipper = left.text_input("Shipper", "Surat Textiles Pvt Ltd")
        consignee = right.text_input("Consignee", "Hudson Apparel Inc")
        end_user = left.text_input("End user (optional)")
        value = right.number_input("Customs value (USD)", min_value=0.0, value=10000.0)
        origin = left.text_input("Origin country", "India")
        destination = right.text_input("Destination country", "United States")
        submitted = st.form_submit_button("Run compliance check")
    if submitted:
        thread = f"t{len(audit.read())}-{id(st.session_state)}"
        config = {"configurable": {"thread_id": thread}}
        raw = dict(description=description, shipper=shipper, consignee=consignee, end_user=end_user,
                   origin=origin, destination=destination, value_usd=value)
        with st.spinner("Checking..."):
            state = graph().invoke({"raw_input": raw}, config)
        st.session_state.update(thread=thread, report=state["report"])
        save(state["report"])

    report = st.session_state.get("report")
    if report:
        show(report)
        if report["officer_decision"] is None:
            st.markdown("### Compliance officer review")
            officer = st.text_input("Officer name")
            codes = [c["code"] for c in report["hs_codes"]]
            chosen = st.selectbox("HS code", codes) if codes else None
            notes = st.text_input("Notes")
            options = ["approve", "reject", "hold"] if report["status"] == "pending_review" else ["reject", "hold"]
            decision = st.radio("Decision", options, horizontal=True, index=len(options) - 1)
            if st.button("Submit decision"):
                if len(officer.strip()) < 2:
                    st.error("Enter the officer name.")
                else:
                    config = {"configurable": {"thread_id": st.session_state["thread"]}}
                    answer = dict(officer=officer, decision=decision, hs_code=chosen, notes=notes)
                    state = graph().invoke(Command(resume=answer), config)
                    st.session_state["report"] = state["report"]
                    save(state["report"])
                    st.rerun()

with browse_tab:
    files = sorted(REPORTS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        st.info("No reports yet.")
    else:
        pick = st.selectbox("Report", files, format_func=lambda p: p.stem)
        show(json.loads(pick.read_text(encoding="utf-8")))

with audit_tab:
    if audit.verify():
        st.success("Audit log hash chain is intact.")
    else:
        st.error("Audit log has been altered.")
    st.dataframe([{k: str(e[k]) for k in ("time", "report_id", "event", "details")} for e in audit.read()])

with ask_tab:
    if not llm.enabled():
        st.info("Set LLM_MODEL and an API key in .env to use the LangChain agent (see README).")
    else:
        question = st.text_input("Question")
        if st.button("Ask") and question:
            from compliance.agent import ask
            answer = ask(question)
            audit.record("agent", "question", {"question": question, "answer": answer})
            st.write(answer)
