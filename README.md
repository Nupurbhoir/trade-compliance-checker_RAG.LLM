<div align="center">

# 🛃 Trade Compliance Checker

**Classify the goods. Screen the parties. Estimate the duty. Let a human decide.**

`LangGraph` · `MCP` · `RAG` · `Pydantic` · `LangChain` · `Streamlit` · `Python 3.11+`

`16/16 tests passed` · `10/10 evaluation shipments` · `works without an API key`

</div>

> ⚠️ **Advisory only.** All sanctions names, codes and tax rates are demo data. This is not legal or customs advice.

**Author:** Nupur Vijay Bhoir · **Subject:** RAG and LLM · **Problem Statement 43**

---

## 📑 Contents
[The problem](#-the-problem) · [Architecture](#-architecture) · [Workflow](#-workflow) · [Screenshots](#-screenshots) · [Guardrails](#-guardrails) · [Results](#-results) · [Run it](#-run-it) · [Limitations](#-limitations)

## 🎯 The problem

Before goods cross a border, four questions need answers:

| Question | What this project does |
|---|---|
| 📦 What is the product? | Suggests up to 3 **HS codes**, each with a schedule citation |
| 🚫 Is anyone or any place banned? | **Screens** shipper, consignee, end user, countries and description |
| 💰 How much tax? | Estimates **duty + import tax** for 5 destinations |
| 👩‍⚖️ Who decides? | A **compliance officer** approves, rejects or holds |

## 🏗 Architecture

```mermaid
flowchart LR
    U([👤 User]) --> UI[Streamlit UI<br/>app.py]
    UI --> G[LangGraph workflow<br/>graph.py + nodes.py]
    UI -.optional.-> AG[LangChain agent<br/>agent.py]
    G -->|stdio| S[[MCP server<br/>3 tools + 1 resource]]
    AG -->|stdio| S
    S --> T[tools.py]
    T --> D[(HS codes<br/>Sanctions<br/>Tariffs)]
    G --> R[Guide retrieval<br/>rag.py]
    R --> M[(Markdown guides)]
    G --> A[(Hash-chained<br/>audit log)]
    G -.optional.-> L[LLM via Pydantic AI<br/>re-rank + summary]
```

## 🔀 Workflow

```mermaid
flowchart TD
    A([Shipment]) --> B{Input valid?}
    B -- No --> N[needs_info<br/>no checks run]
    B -- Yes --> C[Suggest HS codes]
    C --> D{Sanctions clear?}
    D -- Yes --> E[Calculate tariff]
    D -- No --> F[🚨 Escalate<br/>no tariff]
    E --> H[Draft report]
    F --> H
    N --> H
    H --> I{{⏸ Officer review}}
    I --> J([approved / rejected / on_hold])
```

### One shipment, step by step

```mermaid
sequenceDiagram
    actor User
    participant Graph as LangGraph
    participant MCP as MCP server
    actor Officer
    User->>Graph: shipment details
    Graph->>MCP: hs_code_lookup
    MCP-->>Graph: codes + citations
    Graph->>MCP: sanctions_check
    MCP-->>Graph: clear or failed
    alt clear
        Graph->>MCP: tariff_lookup
        MCP-->>Graph: duty + import tax
    else failed
        Graph->>Graph: escalate (tariff blocked)
    end
    Graph->>Officer: draft report (paused)
    Officer->>Graph: approve / reject / hold
    Graph-->>User: final report
```

### Report status

```mermaid
stateDiagram-v2
    [*] --> pending_review: sanctions clear
    [*] --> escalated: sanctions failed
    [*] --> needs_info: bad input or no HS code
    pending_review --> approved
    pending_review --> rejected
    pending_review --> on_hold
    escalated --> rejected
    escalated --> on_hold
    needs_info --> rejected
    needs_info --> on_hold
```

## 🖥 Screenshots

| New shipment | Clear result |
|---|---|
| ![New shipment form](docs/screenshots/new-shipment.png) | ![Pending review report](docs/screenshots/clear-result.png) |
| **Sanctions match** | **Audit trail** |
| ![Escalated report](docs/screenshots/escalated.png) | ![Audit trail](docs/screenshots/audit-trail.png) |

## 🛡 Guardrails

| Layer | Rule |
|---|---|
| Graph | A failed screening routes to `escalate`; tariff is never reached |
| Fail closed | Unknown country or screening error counts as **failed** |
| Schema | Every HS code needs a matching chapter and heading citation |
| Approval | Named officer, sanctions clear, cited code only |
| LLM | May only reorder retrieved codes and write the summary |
| Audit | SHA-256 hash chain detects edits to earlier lines |

```mermaid
flowchart LR
    E1[Entry 1<br/>hash h1] --> E2[Entry 2<br/>prev h1, hash h2] --> E3[Entry 3<br/>prev h2, hash h3]
```

## 📊 Results

| Check | Score |
|---|---|
| pytest suite | **16 / 16** |
| HS code, first choice | **10 / 10** |
| Sanctions status | **10 / 10** |

```mermaid
pie showData title 10 evaluation shipments
    "Cleared to officer review" : 7
    "Escalated" : 3
```

**Estimated duty + import tax** on USD 10,000 of cotton T-shirts (HS 610910, demo rates):

```mermaid
xychart-beta
    x-axis [India, EU, UK, USA, UAE]
    y-axis "USD" 0 --> 4500
    bar [4160, 3440, 3440, 1650, 1025]
```

> The evaluation cases and search keywords were written together, so 10/10 is optimistic.

## 🚀 Run it

```bash
git clone https://github.com/Nupurbhoir/trade-compliance-checker_RAG.LLM.git
cd trade-compliance-checker_RAG.LLM
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

```bash
python -m pytest -q      # tests
python evaluate.py       # 10-shipment evaluation
```

**Optional LLM features:** copy `.env.example` to `.env`, uncomment `LLM_MODEL` and `GROQ_API_KEY`, and add your key.
**Optional semantic search:** `pip install sentence-transformers` and set `USE_EMBEDDINGS=1`.

### Try these

| Change | Expected |
|---|---|
| Default form | `pending_review`, duty USD 1,650 |
| Destination `Iran` | `escalated` |
| Consignee `RED FALCON TRADING, L.L.C.` | `escalated` |
| Description `pumps for re-export to Iran` | `escalated` |
| Value `0` | `needs_info` |

## 📁 Project structure

```text
├── app.py                  # Streamlit UI
├── evaluate.py             # evaluation runner
├── compliance/
│   ├── graph.py            # LangGraph state machine
│   ├── nodes.py            # workflow steps
│   ├── mcp_server.py       # MCP tools and resource
│   ├── mcp_client.py       # MCP client
│   ├── tools.py            # HS search, screening, tariff
│   ├── rag.py              # guide retrieval
│   ├── schemas.py          # Pydantic guardrails
│   ├── audit.py            # hash-chained log
│   ├── llm.py / agent.py   # optional AI
│   └── data/               # CSV, JSON, guides
├── eval/shipments.json
└── tests/
```

## ⚠ Limitations

- Default search is TF-IDF (word matching): `sunblock spectacles` finds nothing, `shirts of silk` suggests cotton T-shirts.
- 42 HS codes and 5 destinations only; no trade agreements or licences.
- Pending reviews are lost on restart; officer names are not authenticated.
- The "Ask the agent" tab relies on prompt rules and does not screen the goods description.
- The audit chain does not detect removal of the newest lines.
