# Trade Compliance Checker (Problem Statement 43)

Takes a shipment, suggests cited HS codes, screens sanctions, estimates tariffs, drafts a typed
report and waits for a compliance officer. **Advisory only. All data is demo data.**

## Run it (Python 3.11 or newer)
    python -m venv .venv
    .venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py

Checks:

    python -m pytest -q
    python evaluate.py

No API key is needed. For the LLM features (candidate re-ranking, summary, "Ask the agent" tab),
copy `.env.example` to `.env`, uncomment the two lines and add a free Groq key from console.groq.com.

## Architecture
    parse-shipment -> suggest-HS-codes -> sanctions-check -+-> tariff-calculation -+-> draft-report -> officer-review
           |                                               +-> escalate -----------+        ^
           +------------------------- invalid input ----------------------------------------+

| Requirement | File |
|---|---|
| Custom MCP server (3 tools, 1 resource) | `compliance/mcp_server.py`, `mcp_client.py` |
| LangGraph state machine, interrupt for review | `compliance/graph.py`, `nodes.py` |
| LangChain document loaders and tool agent | `compliance/rag.py`, `agent.py` |
| Pydantic schemas and Pydantic AI typed output | `compliance/schemas.py`, `llm.py` |
| Guardrails and audit log | `schemas.py`, `nodes.py`, `audit.py` |
| Streamlit UI and report browser | `app.py` |
| 10-shipment eval set | `eval/shipments.json`, `evaluate.py` |

## Guardrails
- Sanctions failure, unknown country or screening error: escalate, no tariff, no approval.
- Every HS code carries a section/chapter/heading citation, validated by Pydantic.
- The LLM can only reorder retrieved codes and word the summary.
- Fixed advisory disclaimer. Approval needs a named officer.
- Hash-chained audit log (`audit_log.jsonl`).

## Compliance data
| File | Contents |
|---|---|
| `data/hs_codes.csv` | 42 HS 2022 subheadings with short descriptions, keywords and illustrative duty rates for US, EU, India, UK, UAE |
| `data/sanctions.json` | **Fictional** listed entities and a simplified demo embargo list |
| `data/tariffs.json` | Destination mapping and assumed import tax rates |
| `data/guides/` | Short teaching guides used for retrieval |

Descriptions are paraphrased and codes were entered by hand; verify them against the official schedule.

## Evaluation
On the included set: HS top-1 10/10, sanctions status 10/10 (keyword search, no LLM).
This is optimistic: the eval set and keyword list were written together.

## Known limitations
- Default HS search is TF-IDF (lexical). "Handheld cellular telephones" or "sunblock spectacles"
  return nothing, and "shirts of silk" wrongly suggests a cotton T-shirt. The officer review exists
  for this. `USE_EMBEDDINGS=1` switches to semantic embeddings (not evaluated).
- 42 codes only. Duty estimate ignores trade agreements, valuation rules and licences.
- Pending reviews are held in memory and are lost when the app restarts.
- The officer name is typed, not authenticated. The audit chain detects edits to earlier lines,
  but not removal of the newest lines.
