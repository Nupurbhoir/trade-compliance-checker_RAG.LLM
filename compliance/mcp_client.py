"""Small synchronous MCP client: starts the server as a subprocess and calls one tool."""
import asyncio
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent


async def _call(name: str, arguments: dict) -> dict:
    server = StdioServerParameters(command=sys.executable, args=["-m", "compliance.mcp_server"], cwd=str(ROOT),
                                   env=dict(os.environ))
    async with Client(server) as client:
        result = await client.call_tool(name, arguments)
        if result.is_error or result.structured_content is None:
            raise RuntimeError(f"MCP tool {name} failed: {result.content}")
        return result.structured_content


def call_tool(name: str, arguments: dict) -> dict:
    return asyncio.run(_call(name, arguments))
