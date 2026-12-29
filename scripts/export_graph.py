"""Export the compiled graph in two formats, without remote renderers."""

from html import escape
from itertools import pairwise

from app.core.config import ROOT
from app.graph.workflow import build


def export():
    graph = build().get_graph()
    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    (out / "agent_flow.mmd").write_text(graph.draw_mermaid(), encoding="utf8")
    edges = {(e.source, e.target) for e in graph.edges}
    labels = {
        "__start__": "Start",
        "calling": "Calling agent",
        "customer": "Customer input",
        "detail": "Detail agent",
        "decision": "Decision agent",
        "schedule": "Schedule",
        "faq": "RAG lookup",
        "human": "Human review",
        "__end__": "End",
    }
    assert set(graph.nodes) == set(labels)
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="860" viewBox="0 0 1120 860"><title>Repair orchestration and compiled routing table</title><rect width="1120" height="860" rx="16" fill="#f5f8fa"/><g font-family="Segoe UI, Arial, sans-serif">'
    ]

    def txt(x, y, value, size=17, fill="#193244", bold=400):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{bold}" fill="{fill}">{escape(value)}</text>'
        )

    txt(44, 48, "SHRAMII    /    EXECUTION GRAPH", 14, "#097467", 700)
    txt(44, 93, "From first contact to a reserved visit", 32, bold=700)
    txt(
        44,
        126,
        "A completed confirmation through the graph. Each pause saves the current state in PostgreSQL.",
        18,
    )
    # Walk a real path including both interactive returns, then list every outgoing edge.
    path = [
        "__start__",
        "calling",
        "customer",
        "calling",
        "detail",
        "customer",
        "calling",
        "detail",
        "decision",
        "schedule",
        "__end__",
    ]
    assert all((a, b) in edges for a, b in pairwise(path))
    for i, node in enumerate(path):
        x = 44 + i % 6 * 175
        y = 155 + i // 6 * 74
        color = "#087669" if node == "customer" else "#16364b"
        parts.append(f'<rect x="{x}" y="{y}" rx="8" width="156" height="51" fill="{color}"/>')
        txt(x + 10, y + 31, str(i + 1).zfill(2), 13, "#a3dfd4")
        txt(x + 33, y + 31, labels[node], 15, "white", 600)
        if i not in (5, 10):
            txt(x + 156, y + 32, "→", 19, "#467283")
    txt(44, 341, "All routes from the compiled StateGraph", 23, bold=700)
    txt(44, 373, "Source", 15, "#087669", 700)
    txt(302, 373, "Possible next nodes", 15, "#087669", 700)
    for i, src in enumerate(labels):
        if src == "__end__":
            continue
        y = 408 + i * 49
        parts.append(f'<path d="M44 {y - 22} H1076" stroke="#d1e0e7"/>')
        txt(44, y + 6, labels[src], 17, bold=600)
        txt(302, y + 6, "   /   ".join(labels[t] for t in labels if (src, t) in edges))
    txt(
        44,
        823,
        "Customer input and human review are LangGraph interrupts. Resume with a reply or an operator decision.",
        16,
        "#395669",
    )
    (out / "agent_flow.svg").write_text("".join(parts) + "</g></svg>", encoding="utf8")


if __name__ == "__main__":
    export()
