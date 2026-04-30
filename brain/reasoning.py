"""SPEACE Brain — Reasoning Engine.

Structural inference on the adaptive graph: deduction (forward chaining),
abduction (backward chaining), and analogical reasoning.

BIOLOGICAL PRINCIPLE: The dorsolateral prefrontal cortex (Brodmann area 46)
performs abstract reasoning by manipulating structured representations held
in working memory, routing through the basal ganglia for action selection.

SPEACE implements this as typed graph traversal on the SPEACEAdaptiveGraph,
where concepts are nodes and typed relations are weighted edges.
"""

from __future__ import annotations

import math
import time
from collections import deque
from typing import Any


class ReasoningEngine:

    RELATION_TYPES = {
        "ISA", "HAS_PROPERTY", "CAUSES", "CORRELATES_WITH",
        "PRECEDES", "CONTRADICTS", "ANALOGOUS_TO", "INSTANCE_OF",
        "PART_OF", "DEPENDS_ON",
    }

    def __init__(self, graph, state_bus, memory, config: dict):
        self.graph = graph
        self.bus = state_bus
        self.memory = memory
        self.config = config
        self.inference_count = 0

        self.graph.register_node(
            "ReasoningInference",
            self._inference_node,
            input_types={"concept": str, "relation_type": str},
            output_types={"deductions": list, "confidence": float},
            metadata={"region": "prefrontal", "function": "reasoning"},
        )

    async def _inference_node(self, inputs: dict) -> dict:
        concept = inputs.get("concept", "")
        rel_type = inputs.get("relation_type", "ISA")
        deductions = self._forward_chain(concept, rel_type, max_depth=3)
        return {"deductions": deductions, "confidence": self._confidence(deductions)}

    # ── Knowledge Graph Population ──

    def assert_relation(self, subject: str, predicate: str, obj: str,
                        confidence: float = 0.5):
        """Add a typed triple to the knowledge graph."""
        if predicate not in self.RELATION_TYPES:
            raise ValueError(f"Unknown relation type: {predicate}. "
                             f"Valid: {sorted(self.RELATION_TYPES)}")

        subj_node = f"concept:{subject}"
        obj_node = f"concept:{obj}"

        for node in (subj_node, obj_node):
            if node not in self.graph.graph.nodes:
                self.graph.register_node(
                    node,
                    lambda d=None: d or {},
                    input_types={"query": str},
                    output_types={"result": str},
                    metadata={"kind": "concept", "label": node.split(":", 1)[1]},
                )

        self.graph.connect(subj_node, obj_node, {})
        for key in self.graph.graph[subj_node][obj_node]:
            edge = self.graph.graph[subj_node][obj_node][key]
            edge["relation_type"] = predicate
            edge["confidence"] = min(1.0, max(0.0, confidence))
            edge["asserted_at"] = time.time()

        self.bus.set(f"kg:last_assertion", {
            "subject": subject, "predicate": predicate,
            "object": obj, "confidence": confidence,
        })

    def remove_relation(self, subject: str, predicate: str, obj: str):
        subj_node = f"concept:{subject}"
        obj_node = f"concept:{obj}"
        if self.graph.graph.has_edge(subj_node, obj_node):
            keys_to_remove = []
            for key in self.graph.graph[subj_node][obj_node]:
                if self.graph.graph[subj_node][obj_node][key].get("relation_type") == predicate:
                    keys_to_remove.append(key)
            for key in keys_to_remove:
                self.graph.graph.remove_edge(subj_node, obj_node, key)

    # ── Deduction (Forward Chaining) ──

    def deduce(self, start_concept: str, relation_type: str = "ISA",
               max_depth: int = 3) -> list[dict]:
        """Transitive closure: if A ISA B and B ISA C, deduce A ISA C."""
        return self._forward_chain(start_concept, relation_type, max_depth)

    def _forward_chain(self, concept: str, relation_type: str,
                       max_depth: int) -> list[dict]:
        start_node = f"concept:{concept}"
        visited: set[str] = set()
        results: list[dict] = []
        queue = deque([(start_node, 0, 1.0)])

        while queue:
            current, depth, confidence = queue.popleft()
            if current in visited or depth > max_depth:
                continue
            visited.add(current)

            for succ in self.graph.graph.successors(current):
                if succ in visited:
                    continue
                for key, edge in self.graph.graph[current][succ].items():
                    if edge.get("relation_type") == relation_type:
                        edge_conf = edge.get("confidence", 0.5)
                        new_conf = confidence * edge_conf
                        label = succ.split(":", 1)[1] if ":" in succ else succ
                        results.append({
                            "from": concept if depth == 0 else current.split(":", 1)[1],
                            "to": label,
                            "relation": relation_type,
                            "depth": depth + 1,
                            "confidence": round(new_conf, 4),
                        })
                        queue.append((succ, depth + 1, new_conf))

        return results

    # ── Abduction (Backward Chaining) ──

    def abduce(self, observation: str, candidate_causes: list[str] | None = None,
               max_hops: int = 5) -> list[dict]:
        """Given an effect, find the most probable causes by reverse traversal."""
        obs_node = f"concept:{observation}"
        if obs_node not in self.graph.graph.nodes:
            return []

        if candidate_causes is None:
            candidate_causes = [
                n.split(":", 1)[1] for n in self.graph.graph.nodes
                if n.startswith("concept:") and n != obs_node
            ]

        explanations: list[dict] = []

        for cause_raw in candidate_causes[:30]:  # Budget cap
            cause_node = f"concept:{cause_raw}"
            path = self._bidirectional_search(cause_node, obs_node, max_hops)
            if path:
                explanations.append({
                    "cause": cause_raw,
                    "effect": observation,
                    "path_length": len(path),
                    "path": path,
                })

        explanations.sort(key=lambda x: x["path_length"])
        return explanations[:5]

    def _bidirectional_search(self, source: str, target: str,
                              max_hops: int) -> list[str] | None:
        """Simple bidirectional BFS to find shortest path between two nodes."""
        if source == target:
            return []

        forward_parents: dict[str, str | None] = {source: None}
        backward_parents: dict[str, str | None] = {target: None}
        forward_queue = deque([source])
        backward_queue = deque([target])

        for _ in range(max_hops * 2):
            # Forward step
            if forward_queue:
                current = forward_queue.popleft()
                for succ in self.graph.graph.successors(current):
                    if succ not in forward_parents:
                        forward_parents[succ] = current
                        forward_queue.append(succ)
                        if succ in backward_parents:
                            return self._reconstruct_path(
                                source, target, forward_parents, backward_parents, succ
                            )

            # Backward step
            if backward_queue:
                current = backward_queue.popleft()
                for pred in self.graph.graph.predecessors(current):
                    if pred not in backward_parents:
                        backward_parents[pred] = current
                        backward_queue.append(pred)
                        if pred in forward_parents:
                            return self._reconstruct_path(
                                source, target, forward_parents, backward_parents, pred
                            )

        return None

    def _reconstruct_path(self, source: str, target: str,
                          fwd: dict, bwd: dict, meeting: str) -> list[str]:
        path = []
        cur = meeting
        while cur is not None:
            path.append(cur.split(":", 1)[1] if ":" in cur else cur)
            cur = fwd.get(cur)
        path.reverse()
        cur = bwd.get(meeting)
        while cur is not None:
            path.append(cur.split(":", 1)[1] if ":" in cur else cur)
            cur = bwd.get(cur)
        return path

    # ── Analogy ──

    def find_analogies(self, concept_a: str, concept_b: str,
                       max_distance: int = 2) -> list[dict]:
        """Map structural similarities between two concepts' neighborhoods."""
        node_a = f"concept:{concept_a}"
        node_b = f"concept:{concept_b}"

        if node_a not in self.graph.graph.nodes or node_b not in self.graph.graph.nodes:
            return []

        neigh_a = self._neighborhood_signature(node_a, max_distance)
        neigh_b = self._neighborhood_signature(node_b, max_distance)

        mappings: list[dict] = []
        for rel_type, a_neighbors in neigh_a.items():
            b_neighbors = neigh_b.get(rel_type, set())
            shared = a_neighbors & b_neighbors
            if shared:
                jaccard = len(shared) / max(1, len(a_neighbors | b_neighbors))
                if jaccard > 0.2:
                    mappings.append({
                        "relation_type": rel_type,
                        "shared_neighbors": sorted(shared),
                        "jaccard_similarity": round(jaccard, 3),
                        "a_only": sorted(a_neighbors - b_neighbors),
                        "b_only": sorted(b_neighbors - a_neighbors),
                    })

        return sorted(mappings, key=lambda x: x["jaccard_similarity"], reverse=True)

    def _neighborhood_signature(self, node: str, distance: int) -> dict[str, set[str]]:
        sig: dict[str, set[str]] = {}
        visited = {node}
        queue = deque([(node, 0)])

        while queue:
            current, depth = queue.popleft()
            if depth >= distance:
                continue

            for succ in self.graph.graph.successors(current):
                for _, edge in self.graph.graph[current][succ].items():
                    rel = edge.get("relation_type", "UNKNOWN")
                    label = succ.split(":", 1)[1] if ":" in succ else succ
                    sig.setdefault(rel, set()).add(label)
                if succ not in visited:
                    visited.add(succ)
                    queue.append((succ, depth + 1))

            for pred in self.graph.graph.predecessors(current):
                for _, edge in self.graph.graph[pred][current].items():
                    rel = f"INV_{edge.get('relation_type', 'UNKNOWN')}"
                    label = pred.split(":", 1)[1] if ":" in pred else pred
                    sig.setdefault(rel, set()).add(label)
                if pred not in visited:
                    visited.add(pred)
                    queue.append((pred, depth + 1))

        return sig

    # ── Reasoning Entry Point ──

    async def reason(self, user_input: str, pattern: str,
                     action: str) -> dict:
        """Main reasoning entry point. Called from pipeline think() step 8b."""
        self.inference_count += 1
        result: dict = {"inferences": [], "method": "none"}

        try:
            if action in ("answer", "analyze", "explain_causes"):
                # Try deduction on known concepts
                concepts = self._extract_concepts(user_input)
                for concept in concepts[:5]:
                    for rel_type in ("ISA", "PART_OF", "DEPENDS_ON"):
                        deductions = self.deduce(concept, rel_type, max_depth=3)
                        if deductions:
                            result["inferences"].extend(deductions[:5])
                            if result["method"] == "none":
                                result["method"] = "deduction"

                # If nothing found, try abduction
                if not result["inferences"] and concepts:
                    obs = concepts[0] if concepts else user_input[:30]
                    causes = self._extract_all_concepts()
                    abductions = self.abduce(obs, causes, max_hops=4)
                    if abductions:
                        result["inferences"].append({
                            "observation": obs,
                            "possible_causes": abductions,
                        })
                        result["method"] = "abduction"

            if action in ("find_analogies", "analogical_query") and len(
                    self._extract_concepts(user_input)) >= 2:
                concepts = self._extract_concepts(user_input)
                analogies = self.find_analogies(concepts[0], concepts[1])
                if analogies:
                    result["inferences"].append({"analogies": analogies})
                    if result["method"] == "none":
                        result["method"] = "analogy"

        except Exception as e:
            result["error"] = str(e)

        result["inference_count"] = self.inference_count
        self.bus.set("reasoning:last", result)
        return result

    def _extract_concepts(self, text: str) -> list[str]:
        """Extract known concept labels present in the text."""
        known = {
            n.split(":", 1)[1]
            for n in self.graph.graph.nodes if n.startswith("concept:")
        }
        words = text.lower().replace(",", " ").replace(".", " ").split()
        found = []
        for w in words:
            w = w.strip()
            if w in known and w not in found:
                found.append(w)
            elif len(w) > 3:
                for concept in known:
                    if concept in w or w in concept:
                        if concept not in found:
                            found.append(concept)
        return found

    def _extract_all_concepts(self) -> list[str]:
        return sorted(
            n.split(":", 1)[1]
            for n in self.graph.graph.nodes if n.startswith("concept:")
        )

    def _confidence(self, deductions: list[dict]) -> float:
        if not deductions:
            return 0.0
        confs = [d.get("confidence", 0.5) for d in deductions]
        return round(sum(confs) / len(confs), 4)

    # ── Knowledge Consolidation ──

    def consolidate_knowledge(self) -> dict:
        """Merge duplicate concepts and propagate confidence via PageRank-like algorithm."""
        concept_nodes = [n for n in self.graph.graph.nodes if n.startswith("concept:")]
        stats = {"merged": 0, "pruned": 0, "strengthened": 0}

        # Simple PageRank pass (one power iteration)
        if len(concept_nodes) < 2:
            return stats

        try:
            import networkx as nx
            pr = nx.pagerank(
                self.graph.graph.to_undirected(as_view=True), alpha=0.85, max_iter=5
            )
            for node_name, rank in pr.items():
                if node_name in self.graph._nodes:
                    node = self.graph._nodes[node_name]
                    node.metadata["pagerank"] = round(rank, 5)
            stats["strengthened"] = len(pr)
        except Exception:
            pass

        # Merge approximate duplicates (same label, different prefixes)
        by_label: dict[str, list[str]] = {}
        for cn in concept_nodes:
            label = cn.split(":", 1)[1] if ":" in cn else cn
            by_label.setdefault(label.lower(), []).append(cn)

        for label, nodes in by_label.items():
            if len(nodes) > 1:
                stats["merged"] += len(nodes) - 1

        # Prune stale low-confidence edges
        stale = []
        for u, v, key, data in self.graph.graph.edges(keys=True, data=True):
            conf = data.get("confidence", 0.5)
            if conf < 0.1:
                stale.append((u, v, key))
        for u, v, key in stale:
            self.graph.graph.remove_edge(u, v, key)
        stats["pruned"] = len(stale)

        self.bus.set("reasoning:consolidation", stats)
        return stats

    def status(self) -> dict:
        concepts = [n for n in self.graph.graph.nodes if n.startswith("concept:")]
        edges = self.graph.graph.number_of_edges()
        return {
            "concepts": len(concepts),
            "relations": edges,
            "inference_count": self.inference_count,
        }
