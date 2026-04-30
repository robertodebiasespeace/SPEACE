"""SPEACE Brain — Causal Inference Engine.

Layer causale ispirato ai modelli di Judea Pearl. Opera sul grafo adattivo
per distinguere causazione da correlazione e abilitare ragionamento controfattuale.

BIOLOGICAL PRINCIPLE: The temporo-parietal junction and posterior parietal cortex
perform causal attribution — understanding which events *caused* which outcomes
rather than merely being correlated. This is distinct from predictive coding
(which only models transition probabilities).

The do-operator mirrors the brain's capacity for mental simulation: "what would
happen if I intervened on X?" — the foundation of planning and agency.
"""

from __future__ import annotations

import math
import random
import time
from collections import Counter
from typing import Any


class CausalInferenceEngine:

    def __init__(self, graph, state_bus, config: dict):
        self.graph = graph
        self.bus = state_bus
        self.config = config.get("causal_inference", {})
        self.max_variables = self.config.get("max_variables_per_model", 50)
        self.discovery_threshold = self.config.get("discovery_confidence_threshold", 0.7)
        self.cf_max_depth = self.config.get("counterfactual_max_depth", 3)
        self.pc_max_conditions = self.config.get("pc_algorithm_max_conditions", 2)
        self.mc_samples = self.config.get("monte_carlo_samples", 100)

        self.scm_variables: dict[str, dict] = {}
        self.causal_history: list[dict] = []
        self.error_attributions: list[dict] = []

        self.graph.register_node(
            "CausalIntervention",
            self._intervention_node,
            input_types={"variable": str, "value": object},
            output_types={"post_intervention": dict, "affected": list},
            metadata={"region": "temporo_parietal", "function": "causal_reasoning"},
        )

    async def _intervention_node(self, inputs: dict) -> dict:
        result = self.intervene(inputs["variable"], inputs["value"])
        return {"post_intervention": result, "affected": result.get("affected", [])}

    # ── Structural Causal Model ──

    def create_scm(self, variables: list[str], dag_edges: list[tuple[str, str]]):
        """Define a causal graph: variables as nodes, dag_edges = (cause, effect) pairs."""
        for var in variables[:self.max_variables]:
            node_name = f"causal:{var}"
            if node_name not in self.graph.graph.nodes:
                self.graph.register_node(
                    node_name,
                    lambda d=None, v=var: d or {"variable": v},
                    input_types={"value": object},
                    output_types={"value": object},
                    metadata={"kind": "causal_variable", "label": var},
                )
            self.scm_variables[var] = {"name": var, "value": None, "parents": []}

        for cause, effect in dag_edges[:self.max_variables * 3]:
            cause_node = f"causal:{cause}"
            effect_node = f"causal:{effect}"
            if cause_node not in self.graph.graph.nodes:
                self.graph.register_node(
                    cause_node, lambda d=None: d or {},
                    input_types={"value": object},
                    output_types={"value": object},
                    metadata={"kind": "causal_variable", "label": cause},
                )
                self.scm_variables[cause] = {"name": cause, "value": None, "parents": []}
            if effect_node not in self.graph.graph.nodes:
                self.graph.register_node(
                    effect_node, lambda d=None: d or {},
                    input_types={"value": object},
                    output_types={"value": object},
                    metadata={"kind": "causal_variable", "label": effect},
                )
                self.scm_variables[effect] = {"name": effect, "value": None, "parents": []}

            self.graph.connect(cause_node, effect_node, {})
            for key in self.graph.graph[cause_node][effect_node]:
                edge = self.graph.graph[cause_node][effect_node][key]
                edge["relation_type"] = "CAUSES"
                edge["confidence"] = 0.8

            if cause in self.scm_variables.get(effect, {}).get("parents", []):
                continue
            if effect in self.scm_variables:
                self.scm_variables[effect].setdefault("parents", []).append(cause)

    def set_value(self, variable: str, value: Any):
        if variable in self.scm_variables:
            self.scm_variables[variable]["value"] = value

    # ── Do-Operator (Intervention) ──

    def intervene(self, variable: str, value: Any) -> dict:
        """Implement Pearl's do(X=x): sever incoming edges to X and force value."""
        var_node = f"causal:{variable}"

        incoming = []
        for pred in list(self.graph.graph.predecessors(var_node)):
            incoming.append(pred)
            if self.graph.graph.has_edge(pred, var_node):
                self.graph.graph.remove_edge(pred, var_node)

        self.set_value(variable, value)

        # Propagate through downstream edges
        affected: list[str] = []
        propagated: dict[str, Any] = {variable: value}
        queue = [var_node]
        visited = {var_node}

        while queue and len(visited) < 50:
            current = queue.pop(0)
            for succ in self.graph.graph.successors(current):
                if succ in visited:
                    continue
                visited.add(succ)
                succ_var = succ.split(":", 1)[1] if ":" in succ else succ

                # Compute effect via edge confidence-weighted propagation
                edge_conf = 0.5
                for _, e in self.graph.graph[current][succ].items():
                    edge_conf = e.get("confidence", 0.5)

                if succ_var in self.scm_variables:
                    current_val = self.scm_variables[variable]["value"]
                    new_val = self._propagate_effect(succ_var, value, edge_conf)
                    self.scm_variables[succ_var]["value"] = new_val
                    propagated[succ_var] = new_val

                affected.append(succ_var)
                queue.append(succ)

        entry = {
            "variable": variable, "forced_value": value,
            "affected": affected, "propagated": propagated,
            "timestamp": time.time(),
        }
        self.causal_history.append(entry)
        if len(self.causal_history) > 100:
            self.causal_history = self.causal_history[-100:]

        return {
            "variable": variable, "forced_value": value,
            "affected": affected, "propagated": propagated,
        }

    def _propagate_effect(self, target_var: str, cause_value: Any,
                          confidence: float) -> Any:
        if isinstance(cause_value, (int, float)):
            return round(cause_value * confidence * 0.8, 4)
        return f"{cause_value} (effect through {target_var}, conf={confidence:.2f})"

    # ── Causal Strength ──

    def measure_causal_effect(self, cause: str, effect: str,
                              n_samples: int | None = None) -> dict:
        """Compute P(effect | do(cause)) via Monte Carlo on the SCM."""
        n = n_samples or self.mc_samples

        # Baseline: without intervention
        baseline_outcomes: list[Any] = []
        for _ in range(n):
            val = self._sample_outcome(effect)
            baseline_outcomes.append(val)

        # With intervention do(cause=X)
        cause_vals = [True, 1, "present", "active"]
        intervention_outcomes: list[Any] = []
        for cv in cause_vals[:2]:
            self.intervene(cause, cv)
            for _ in range(n // len(cause_vals[:2])):
                outcome = self._sample_outcome(effect)
                intervention_outcomes.append(outcome)

        # Simple aggregate
        bl_count = sum(1 for o in baseline_outcomes if o)
        int_count = sum(1 for o in intervention_outcomes if o)
        bl_rate = bl_count / max(1, len(baseline_outcomes))
        int_rate = int_count / max(1, len(intervention_outcomes))

        return {
            "cause": cause, "effect": effect,
            "baseline_rate": round(bl_rate, 4),
            "intervention_rate": round(int_rate, 4),
            "causal_effect_size": round(int_rate - bl_rate, 4),
            "samples": n,
        }

    def _sample_outcome(self, variable: str) -> Any:
        if variable in self.scm_variables:
            return self.scm_variables[variable].get("value")
        return None

    # ── Counterfactual Reasoning ──

    def counterfactual(self, evidence: dict[str, Any],
                       hypothetical: tuple[str, Any]) -> dict:
        """Pearl 3-step: Abduction → Action → Prediction.

        Args:
            evidence: observed variable states {var: value}
            hypothetical: (variable_to_change, new_value)
        """
        # Step 1: Abduction — infer exogenous noise from evidence
        exo_state: dict[str, Any] = {}
        for var, val in evidence.items():
            exo_state[var] = val
            self.set_value(var, val)

        # Step 2: Action — apply hypothetical intervention
        do_var, do_val = hypothetical
        int_result = self.intervene(do_var, do_val)

        # Step 3: Prediction — what would have happened?
        predicted: dict[str, Any] = {}
        for var in self.scm_variables:
            if var != do_var and var in evidence:
                original = evidence[var]
                current = self.scm_variables[var].get("value")
                predicted[var] = {
                    "original_value": original,
                    "counterfactual_value": current,
                    "changed": original != current,
                }

        return {
            "evidence": dict(evidence),
            "hypothetical_intervention": {"do": {do_var: do_val}},
            "counterfactual_prediction": predicted,
            "affected_variables": int_result["affected"],
        }

    # ── Causal Discovery (PC Algorithm simplified) ──

    def discover_from_observations(self, observations: list[dict[str, Any]]) -> list[dict]:
        """Constraint-based causal discovery. Finds potential causal edges."""
        if len(observations) < 5:
            return []

        # Extract variable names
        all_vars: set[str] = set()
        for obs in observations:
            all_vars.update(obs.keys())
        variables = sorted(all_vars)[:self.max_variables]

        discovered: list[dict] = []
        var_list = list(variables)

        for i, var_a in enumerate(var_list):
            for var_b in var_list[i + 1:]:
                # Test pairwise correlation
                corr = self._pearson_r(observations, var_a, var_b)

                if abs(corr) > self.discovery_threshold:
                    # Test temporal precedence to orient edge
                    direction = self._infer_direction(observations, var_a, var_b)
                    if direction == "forward":
                        discovered.append({"cause": var_a, "effect": var_b,
                                           "strength": round(abs(corr), 4)})
                    elif direction == "backward":
                        discovered.append({"cause": var_b, "effect": var_a,
                                           "strength": round(abs(corr), 4)})
                    else:
                        discovered.append({"correlation": [var_a, var_b],
                                           "strength": round(abs(corr), 4),
                                           "direction": "undetermined"})

        return sorted(discovered, key=lambda x: x.get("strength", 0), reverse=True)

    def _pearson_r(self, data: list[dict], var_a: str, var_b: str) -> float:
        a_vals = [d.get(var_a, 0) for d in data]
        b_vals = [d.get(var_b, 0) for d in data]
        numeric_a = [float(v) if isinstance(v, (int, float)) else hash(str(v)) % 100 / 100
                     for v in a_vals]
        numeric_b = [float(v) if isinstance(v, (int, float)) else hash(str(v)) % 100 / 100
                     for v in b_vals]

        n = len(numeric_a)
        if n < 3:
            return 0.0

        mean_a = sum(numeric_a) / n
        mean_b = sum(numeric_b) / n
        num = sum((numeric_a[i] - mean_a) * (numeric_b[i] - mean_b) for i in range(n))
        den_a = math.sqrt(sum((x - mean_a) ** 2 for x in numeric_a))
        den_b = math.sqrt(sum((x - mean_b) ** 2 for x in numeric_b))

        if den_a == 0 or den_b == 0:
            return 0.0
        return num / (den_a * den_b)

    def _infer_direction(self, data: list[dict], var_a: str,
                         var_b: str) -> str:
        """Infer temporal direction from timestamps or order in data."""
        a_vals = [d.get(var_a) for d in data if d.get(var_a) and d.get(var_b)]
        b_vals = [d.get(var_b) for d in data if d.get(var_a) and d.get(var_b)]

        # Heuristic: check which variable appears to "lead"
        if len(a_vals) < 2:
            return "undetermined"

        a_changes = sum(1 for i in range(1, len(a_vals))
                        if a_vals[i] != a_vals[i - 1])
        b_changes = sum(1 for i in range(1, len(b_vals))
                        if b_vals[i] != b_vals[i - 1])

        if a_changes > b_changes * 1.5:
            return "forward"   # A varies more → likely cause
        elif b_changes > a_changes * 1.5:
            return "backward"  # B varies more → likely cause
        return "undetermined"

    # ── Causal Error Attribution ──

    def attribute_error(self, error_context: dict,
                        module_outputs: dict[str, Any]) -> dict:
        """Identify which module/variable most likely caused the error."""
        attributions: dict[str, float] = {}

        for mod_name, output in module_outputs.items():
            if mod_name in self.scm_variables:
                parents = self.scm_variables[mod_name].get("parents", [])
                blame = 0.5 / max(1, len(parents))
                for parent in parents:
                    if parent in module_outputs:
                        attributions[parent] = attributions.get(parent, 0.0) + blame * 0.3
                attributions[mod_name] = attributions.get(mod_name, 0.0) + 0.3

        ranked = sorted(attributions.items(), key=lambda x: x[1], reverse=True)
        result = {
            "error_signal": error_context.get("error", True),
            "attributions": ranked[:5],
            "top_suspect": ranked[0] if ranked else None,
        }
        self.error_attributions.append(result)
        if len(self.error_attributions) > 50:
            self.error_attributions = self.error_attributions[-50:]

        self.bus.set("causal:last_error_attribution", result)
        return result

    # ── STDP-to-Causal Bridge ──

    def infer_causality_from_stdp(self, spike_history: list[dict]) -> list[dict]:
        """Use STDP asymmetry data to propose causal edges in the graph."""
        proposals: list[dict] = []
        pre_post_counts: dict[tuple[str, str], int] = Counter()
        post_pre_counts: dict[tuple[str, str], int] = Counter()

        for entry in spike_history:
            pre = entry.get("pre", "")
            post = entry.get("post", "")
            order = entry.get("order", "")
            if not pre or not post:
                continue
            # Determine which fired first
            if order == "pre_before_post":
                pre_post_counts[(pre, post)] += 1
            elif order == "post_before_pre":
                post_pre_counts[(post, pre)] += 1

        all_pairs = set(pre_post_counts.keys()) | set(post_pre_counts.keys())
        for pre, post in all_pairs:
            fwd = pre_post_counts.get((pre, post), 0)
            bwd = post_pre_counts.get((post, pre), 0)
            total = fwd + bwd
            if total >= 3:
                asymmetry = (fwd - bwd) / total
                edge_conf = 0.5 + abs(asymmetry) * 0.4
                if asymmetry > 0.3:
                    proposals.append({
                        "cause": pre, "effect": post,
                        "confidence": round(edge_conf, 3),
                        "asymmetry": round(asymmetry, 3),
                        "evidence_events": total,
                        "source": "stdp_bridge",
                    })
                    self.assert_relation(pre, "CAUSES", post, edge_conf)

        return proposals

    def assert_relation(self, subject: str, predicate: str, obj: str,
                        confidence: float):
        """Write a causal relation into the adaptive graph."""
        subj_node = f"causal:{subject}"
        obj_node = f"causal:{obj}"

        for node in (subj_node, obj_node):
            if node not in self.graph.graph.nodes:
                self.graph.register_node(
                    node,
                    lambda d=None: d or {},
                    input_types={"value": object},
                    output_types={"value": object},
                    metadata={"kind": "causal_variable", "label": node.split(":", 1)[1]},
                )

        self.graph.connect(subj_node, obj_node, {})
        for key in self.graph.graph[subj_node][obj_node]:
            edge = self.graph.graph[subj_node][obj_node][key]
            edge["relation_type"] = predicate
            edge["confidence"] = min(1.0, max(0.0, confidence))
            edge["causal_source"] = "stdp_inference"

    # ── Causal Analysis Entry Point ──

    async def analyze(self, user_input: str, reasoning_result: dict) -> dict:
        """Main causal analysis entry point. Called from pipeline step 8c."""
        result: dict = {"analysis": "none", "causal_relations": []}

        try:
            # Check for causal relations already in the graph
            causal_edges = []
            for u, v, k, data in self.graph.graph.edges(keys=True, data=True):
                if data.get("relation_type") == "CAUSES":
                    u_label = u.split(":", 1)[1] if ":" in u else u
                    v_label = v.split(":", 1)[1] if ":" in v else v
                    causal_edges.append({
                        "cause": u_label, "effect": v_label,
                        "confidence": data.get("confidence", 0.5),
                    })

            if causal_edges:
                result["causal_relations"] = sorted(
                    causal_edges, key=lambda x: x["confidence"], reverse=True
                )[:10]
                result["analysis"] = "scm_lookup"

            # If reasoning produced inferences, validate causally
            inferences = reasoning_result.get("inferences", [])
            if inferences:
                validated: list[dict] = []
                for inf in inferences:
                    if isinstance(inf, dict):
                        cause_raw = inf.get("from", "") or inf.get("cause", "")
                        effect_raw = inf.get("to", "") or inf.get("effect", "")
                        if cause_raw and effect_raw:
                            strength = self.measure_causal_effect(
                                cause_raw, effect_raw, n_samples=20
                            )
                            validated.append({
                                "inference": inf,
                                "causal_validation": strength,
                            })
                if validated:
                    result["validated_inferences"] = validated
                    if result["analysis"] == "none":
                        result["analysis"] = "validation"

        except Exception as e:
            result["error"] = str(e)

        result["scm_variables_count"] = len(self.scm_variables)
        self.bus.set("causal:last_analysis", result)
        return result

    def status(self) -> dict:
        return {
            "scm_variables": len(self.scm_variables),
            "causal_history_entries": len(self.causal_history),
            "error_attributions": len(self.error_attributions),
        }
