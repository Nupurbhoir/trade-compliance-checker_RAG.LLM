# Viva preparation

**30-second pitch.** A shipper enters goods and parties. The system suggests HS codes with
citations, screens sanctions, estimates duty, and drafts a report that a human officer must
approve. If screening fails it stops and escalates.

**Demo order**
1. Default t-shirt shipment: show codes, citation, tariff, then approve.
2. Change destination to Iran: escalation, no tariff, no approve button.
3. Consignee "Red Falcon Trading LLC": name match.
4. Audit trail tab: intact hash chain.

**Likely questions**
- *Why MCP?* It puts data behind a standard tool protocol, so the graph and the agent use the same
  server and the data source can change without changing them.
- *Why LangGraph rather than a plain agent?* The order is fixed and sanctions must never be skipped.
  Conditional edges enforce that in code; an LLM agent could choose to skip a tool.
- *Where is RAG?* HS codes are retrieved by similarity from the catalog, and guide sections are
  loaded, split by heading and retrieved as report references. The LLM chooses only among retrieved codes.
- *TF-IDF vs embeddings?* TF-IDF matches words; embeddings match meaning. TF-IDF is the offline default.
- *What does interrupt() do?* Saves state in the checkpointer and pauses; Command(resume=...) continues.
- *Why Pydantic?* Invalid reports cannot be built, e.g. approved with failed sanctions.
- *How do you avoid hallucinated codes?* Codes come from the catalog, never from the model.
- *Biggest weakness?* Small demo data and lexical search; say so yourself.
