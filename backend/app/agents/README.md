# Agent package

This package implements the investigation workflow. `graph.py` defines shared state, input-aware specialist selection, independent graph nodes, risk assessment and supervisor completion. `runner.py` prepares user-scoped context, invokes the graph with an overall timeout and persists results. `specialists.py` contains the checks and scoring rules; `extractors.py` isolates text parsing; `llm.py` validates optional structured model analysis against exact submission excerpts; `research.py` calls the fixed Tavily search endpoint; and `types.py` defines validated result/evidence shapes.

Evidence and operational boundaries are described in [`docs/AGENT_ARCHITECTURE.md`](../../../docs/AGENT_ARCHITECTURE.md). The graph is intentionally evidence-led: the user's own text is not presented as an independently verified fact, public search results remain unverified leads, and missing provider credentials produce unavailable statuses.
