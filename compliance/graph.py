"""LangGraph state machine with a mandatory escalation branch and human review."""
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from compliance import nodes


class State(TypedDict, total=False):
    raw_input: dict
    report_id: str
    shipment: dict
    errors: list
    hs_codes: list
    sanctions: dict
    escalated: bool
    tariff: dict
    tariff_note: str
    report: dict


def compliance_officer_review(state: State) -> dict:
    # Execution pauses here until the officer resumes with Command(resume=decision).
    decision = interrupt({"report": state["report"]})
    return nodes.apply_decision(state, decision)


def build_graph(checkpointer=None):
    g = StateGraph(State)
    for name in ["parse_shipment", "suggest_hs_codes", "sanctions_check", "escalate",
                 "tariff_calculation", "draft_report"]:
        g.add_node(name, getattr(nodes, name))
    g.add_node("compliance_officer_review", compliance_officer_review)
    g.add_edge(START, "parse_shipment")
    g.add_conditional_edges("parse_shipment", nodes.after_parse, ["suggest_hs_codes", "draft_report"])
    g.add_edge("suggest_hs_codes", "sanctions_check")
    g.add_conditional_edges("sanctions_check", nodes.after_sanctions, ["tariff_calculation", "escalate"])
    g.add_edge("tariff_calculation", "draft_report")
    g.add_edge("escalate", "draft_report")
    g.add_edge("draft_report", "compliance_officer_review")
    g.add_edge("compliance_officer_review", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())
