"""Gossip cascade & trust-network analytics — pure, deterministic, $0.

The town's social graph is read straight from the single source of truth,
`AgentState.bdi.beliefs`:

* **nodes** — the 16 residents;
* **directed edges** — `a → b` with weight `a.trust_scores[b]` in [-1, 1]
  (flagged `betrayal` when `a` remembers `b` cheating them);
* **rumor paths** — every recorded `RumorHop` (who told whom, when).

Community metrics:

* `mean_trust` — average edge weight.
* `polarization` — `4·w⁺·w⁻ · mean|t|`, where `w⁺`/`w⁻` are the shares of total
  |trust| mass on positive/negative edges. It is 0 when the town agrees (all
  warm or all cold, or indifferent) and approaches 1 when opinion mass is split
  evenly between strong love and strong hate.
* `density` — share of the n·(n−1) possible directed opinions that exist.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from app.schemas.world import (
    AgentState,
    NetworkEdge,
    NetworkNode,
    Rumor,
    RumorPath,
    TrustNetwork,
)


def polarization(weights: Sequence[float]) -> float:
    total = sum(abs(w) for w in weights)
    if not weights or total == 0:
        return 0.0
    pos = sum(w for w in weights if w > 0) / total
    neg = sum(-w for w in weights if w < 0) / total
    intensity = total / len(weights)
    return round(min(1.0, 4.0 * pos * neg * intensity), 4)


def build_network(
    agents: Sequence[AgentState], rumors: Sequence[Rumor], boycotted: Collection[str], tick: int
) -> TrustNetwork:
    ids = {a.id for a in agents}
    edges: list[NetworkEdge] = []
    for a in sorted(agents, key=lambda x: x.id):
        hoarders = set(a.bdi.beliefs.known_hoarders)
        for other, t in sorted(a.bdi.beliefs.trust_scores.items()):
            if other in ids and other != a.id:
                edges.append(NetworkEdge(source=a.id, target=other, trust=t, betrayal=other in hoarders))

    incoming: dict[str, list[float]] = {i: [] for i in ids}
    for e in edges:
        incoming[e.target].append(e.trust)
    relayed: dict[str, int] = dict.fromkeys(ids, 0)
    for r in rumors:
        for h in r.hops:
            if h.source in relayed:
                relayed[h.source] += 1

    nodes = [
        NetworkNode(
            id=a.id,
            name=a.name,
            role=a.role,
            reputation=round(sum(incoming[a.id]) / len(incoming[a.id]), 3) if incoming[a.id] else 0.0,
            trusted_by=sum(1 for t in incoming[a.id] if t > 0),
            distrusted_by=sum(1 for t in incoming[a.id] if t < 0),
            rumors_known=len(a.bdi.beliefs.active_rumors),
            rumors_relayed=relayed[a.id],
            boycotted=a.id in boycotted,
        )
        for a in sorted(agents, key=lambda x: x.id)
    ]

    paths = [
        RumorPath(
            rumor_id=r.id,
            text=r.text,
            origin_id=r.origin_id,
            holders=sorted(a.id for a in agents if r.id in a.bdi.beliefs.active_rumors),
            hops=list(r.hops),
        )
        for r in rumors
    ]

    weights = [e.trust for e in edges]
    n = len(agents)
    return TrustNetwork(
        tick=tick,
        nodes=nodes,
        edges=edges,
        rumor_paths=paths,
        mean_trust=round(sum(weights) / len(weights), 4) if weights else 0.0,
        polarization=polarization(weights),
        density=round(len(edges) / (n * (n - 1)), 4) if n > 1 else 0.0,
        positive_edges=sum(1 for w in weights if w > 0),
        negative_edges=sum(1 for w in weights if w < 0),
    )
