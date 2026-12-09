"""Custom MCP server exposing HS lookup, sanctions list and tariff schedule over stdio."""
import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from compliance import tools

mcp = MCPServer("trade-compliance")


@mcp.tool()
def hs_code_lookup(description: str, top_k: int = 3) -> dict[str, Any]:
    """Find candidate HS codes, with schedule citations, for a goods description."""
    return tools.search_hs_codes(description, top_k)


@mcp.tool()
def sanctions_check(parties: list[str], countries: list[str], description: str = "") -> dict[str, Any]:
    """Screen parties and countries against the sanctions list."""
    return tools.check_sanctions(parties, countries, description)


@mcp.tool()
def tariff_lookup(hs_code: str, destination: str, value_usd: float) -> dict[str, Any]:
    """Estimate duty and import tax for an HS code and destination."""
    return tools.lookup_tariff(hs_code, destination, value_usd)


@mcp.resource("compliance://sanctions-list")
def sanctions_list() -> str:
    """The sanctions list in use."""
    return json.dumps(json.loads((tools.DATA / "sanctions.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    mcp.run("stdio")
