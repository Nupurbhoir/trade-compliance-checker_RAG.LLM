"""LangChain tool-using agent for ad hoc questions. Needs LLM_MODEL and an API key."""
import os

from langchain.agents import create_agent
from langchain.tools import tool

from compliance import rag
from compliance.mcp_client import call_tool


@tool
def hs_code_search(description: str) -> dict:
    """Search HS codes for a goods description. Returns codes with citations."""
    return call_tool("hs_code_lookup", {"description": description})


@tool
def sanctions_screen(parties: list[str], countries: list[str]) -> dict:
    """Screen party names and countries against the sanctions list."""
    return call_tool("sanctions_check", {"parties": parties, "countries": countries})


@tool
def tariff_estimate(hs_code: str, destination: str, value_usd: float) -> dict:
    """Estimate duty and import tax."""
    return call_tool("tariff_lookup", {"hs_code": hs_code, "destination": destination, "value_usd": value_usd})


@tool
def compliance_guide_search(question: str) -> list[dict]:
    """Retrieve passages from the compliance guides."""
    return rag.search_guides(question)


PROMPT = """You are a trade compliance assistant. Use the tools; never state an HS code, sanctions
result or rate from memory. Cite the schedule section for every HS code. If sanctions screening
fails, stop, give no tariff, and tell the user to escalate to a compliance officer.
End every answer with: 'Advisory only - verify with a compliance officer.'"""


def ask(question: str) -> str:
    agent = create_agent(os.environ["LLM_MODEL"],
                         tools=[hs_code_search, sanctions_screen, tariff_estimate, compliance_guide_search],
                         system_prompt=PROMPT)
    result = agent.invoke({"messages": [{"role": "user", "content": question}]}, {"recursion_limit": 15})
    return result["messages"][-1].text
