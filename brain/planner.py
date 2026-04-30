"""SPEACE Brain — MCTS Planner.

Symbolic Monte Carlo Tree Search for goal-directed planning.
No LLM during rollout — only graph propagation, memory lookup, and tool simulation.

BIOLOGICAL PRINCIPLE: The prefrontal cortex—basal ganglia loop performs
model-based planning by evaluating candidate action sequences via internal
simulation, modulated by dopamine (reward prediction error).
"""

from __future__ import annotations

import math
import random
import time
from typing import Any


class MCTSNode:
    __slots__ = ("action", "state_hash", "parent", "children",
                 "visits", "total_value", "prior", "terminal")

    def __init__(self, action: str | None, state_hash: str,
                 parent: "MCTSNode | None" = None, prior: float = 0.5):
        self.action = action
        self.state_hash = state_hash
        self.parent = parent
        self.children: list[MCTSNode] = []
        self.visits = 0
        self.total_value = 0.0
        self.prior = prior
        self.terminal = False

    @property
    def value(self) -> float:
        return self.total_value / max(1, self.visits)

    def ucb1(self, exploration: float = 1.5) -> float:
        if self.visits == 0:
            return float("inf")
        if self.parent is None:
            return self.value
        exploitation = self.value
        exploration_term = exploration * math.sqrt(
            math.log(self.parent.visits + 1) / self.visits
        )
        return exploitation + exploration_term


class MCTSPlanner:

    ACTION_TYPES = ["tool", "memory_store", "memory_recall", "graph_add",
                    "graph_query", "llm_analyze", "wait_confirm", "decompose"]

    def __init__(self, graph, state_bus, reasoning_engine,
                 tool_registry, config: dict):
        self.graph = graph
        self.bus = state_bus
        self.reasoning = reasoning_engine
        self.tools = tool_registry
        self.config = config.get("planning", {}).get("mcts", {})
        self.max_iterations = self.config.get("max_iterations", 100)
        self.max_depth = self.config.get("max_depth", 5)
        self.ucb1_weight = self.config.get("ucb1_exploration_weight", 1.5)
        self.rollout_depth = self.config.get("rollout_depth", 3)

        self.plan_count = 0

    # ── Plan Generation ──

    async def plan(self, goal: str, context: dict | None = None,
                   causal_context: dict | None = None) -> dict:
        """Generate a plan for the given goal via MCTS."""
        start_time = time.time()
        self.plan_count += 1

        # Decompose goal into sub-goals if possible
        sub_goals = self.decompose_goal(goal)

        root_state = f"goal:{hash(goal) % 100000}"
        root = MCTSNode(None, root_state, prior=0.5)

        candidates = self._generate_actions(goal, context or {})

        for _ in range(self.max_iterations):
            leaf = self._select(root)
            if not leaf.terminal and leaf.visits > 0:
                leaf = self._expand(leaf, candidates)
            reward = self._simulate(leaf, goal, candidates)
            self._backpropagate(leaf, reward)

        best_path = self._best_path(root)
        plan_steps = self.to_plan_steps(best_path)

        result = {
            "goal": goal,
            "sub_goals": sub_goals,
            "steps": plan_steps,
            "iterations": self.max_iterations,
            "best_score": round(root.children[0].value, 4) if root.children else 0.0,
            "plan_id": self.plan_count,
            "latency_ms": round((time.time() - start_time) * 1000, 1),
        }

        self.bus.set("planner:last_plan", result)
        return result

    def decompose_goal(self, goal_text: str) -> list[dict]:
        """Break a complex goal into sub-goals using reasoning."""
        concepts = self.reasoning._extract_concepts(goal_text)
        sub_goals: list[dict] = []

        for concept in concepts[:5]:
            deductions = self.reasoning.deduce(concept, "DEPENDS_ON", max_depth=2)
            for d in deductions:
                sub_goals.append({
                    "description": f"Soddisfa precondizione: {d.get('to', '')}",
                    "dependency": d.get("to", ""),
                    "priority": 0.6 + d.get("confidence", 0.5) * 0.3,
                })

        if not sub_goals:
            parts = [p.strip() for p in goal_text.replace(" e ", "|").replace(" poi ", "|").split("|")]
            if len(parts) > 1:
                for i, part in enumerate(parts):
                    sub_goals.append({
                        "description": part,
                        "priority": 0.8 - i * 0.1,
                    })

        return sub_goals[:5]

    # ── MCTS Core ──

    def _select(self, node: MCTSNode) -> MCTSNode:
        while node.children:
            node = max(node.children, key=lambda n: n.ucb1(self.ucb1_weight))
        return node

    def _expand(self, node: MCTSNode, candidates: list[dict]) -> MCTSNode:
        for cand in candidates[:8]:
            child_state = f"state:{hash(cand.get('action', '') + node.state_hash) % 100000}"
            child = MCTSNode(cand.get("action", "?"), child_state,
                             parent=node, prior=cand.get("prior", 0.5))
            node.children.append(child)

        if not node.children:
            node.terminal = True
            return node

        return random.choice(node.children)

    def _simulate(self, node: MCTSNode, goal: str,
                  candidates: list[dict]) -> float:
        current = node
        depth = 0

        while depth < self.rollout_depth and not current.terminal:
            if not candidates:
                break
            action = random.choice(candidates[:6])
            reward = self._evaluate_action(action, goal)
            depth += 1
            if reward > 0.7:
                return reward

            state_hash = f"sim:{hash(str(depth) + action.get('action', '')) % 100000}"
            current = MCTSNode(action.get("action", "sim"), state_hash)

        return 0.1 + random.random() * 0.2

    def _backpropagate(self, node: MCTSNode, reward: float):
        while node is not None:
            node.visits += 1
            node.total_value += reward
            node = node.parent

    def _best_path(self, root: MCTSNode) -> list[MCTSNode]:
        path = []
        current = root
        while current.children:
            best = max(current.children,
                       key=lambda n: n.visits if n.visits > 0 else 0)
            path.append(best)
            current = best
        return path

    # ── Action Generation & Evaluation ──

    def _generate_actions(self, goal: str, context: dict) -> list[dict]:
        actions: list[dict] = []

        tools = self.tools.list_tools() if self.tools else []
        for tool in tools[:5]:
            actions.append({
                "action": f"tool:{tool.get('name', 'unknown')}",
                "type": "tool",
                "prior": 0.4,
                "description": tool.get("description", ""),
            })

        actions.append({"action": "memory_recall", "type": "memory_recall", "prior": 0.5})
        actions.append({"action": "graph_query", "type": "graph_query", "prior": 0.45})
        actions.append({"action": "llm_analyze", "type": "llm_analyze", "prior": 0.35})
        actions.append({"action": "decompose", "type": "decompose", "prior": 0.3})

        return actions

    def _evaluate_action(self, action: dict, goal: str) -> float:
        action_name = action.get("action", "")
        action_type = action.get("type", "unknown")

        if "memory" in action_type:
            return 0.5
        elif "graph" in action_type:
            return 0.55
        elif action_type == "tool":
            return 0.4
        elif action_type == "llm_analyze":
            return 0.3
        elif action_type == "decompose":
            return 0.6
        return 0.2

    # ── Serialization ──

    def to_plan_steps(self, path: list[MCTSNode]) -> list[dict]:
        steps: list[dict] = []
        for i, node in enumerate(path):
            steps.append({
                "step": i + 1,
                "action": node.action,
                "confidence": round(node.value, 4),
                "visits": node.visits,
            })
        return steps

    def status(self) -> dict:
        return {"plan_count": self.plan_count}
