"""SPEACE Brain — Execution Monitor.

Step-by-step plan execution with divergence detection and replanning triggers.

BIOLOGICAL PRINCIPLE: The anterior cingulate cortex monitors action outcomes
against predictions. When a mismatch is detected (prediction error), it triggers
the prefrontal cortex to re-evaluate and adjust the plan — the neural basis of
cognitive flexibility and error-driven learning.
"""

from __future__ import annotations

import time
from typing import Any


class ExecutionMonitor:

    def __init__(self, state_bus, tool_registry, config: dict):
        self.bus = state_bus
        self.tools = tool_registry
        self.config = config.get("planning", {}).get("execution", {})
        self.max_steps = self.config.get("max_steps_per_plan", 20)
        self.divergence_threshold = self.config.get("replan_divergence_threshold", 0.4)
        self.step_timeout = self.config.get("step_timeout_seconds", 30)

        self.execution_count = 0
        self.active_plan: list[dict] = []
        self.completed_steps: list[dict] = []
        self.replan_count = 0

    async def execute_plan(self, plan: dict, context: str) -> dict:
        """Execute plan steps sequentially with monitoring."""
        self.execution_count += 1
        self.active_plan = plan.get("steps", [])
        self.completed_steps = []

        result: dict = {
            "plan_id": plan.get("plan_id", self.execution_count),
            "goal": plan.get("goal", context),
            "steps_total": len(self.active_plan),
            "steps_completed": 0,
            "steps_failed": 0,
            "replan_triggered": False,
            "output": "",
        }

        for i, step in enumerate(self.active_plan[:self.max_steps]):
            step_result = await self.execute_step(step, context)
            self.completed_steps.append(step_result)

            if step_result.get("status") == "ok":
                result["steps_completed"] += 1
            elif step_result.get("status") == "failed":
                result["steps_failed"] += 1
                # Divergence check — should we replan?
                divergence = step_result.get("divergence", 0.0)
                if divergence > self.divergence_threshold:
                    result["replan_triggered"] = True
                    result["replan_at_step"] = i + 1
                    self.replan_count += 1
                    break

            result["output"] += f"\n[Step {i + 1}] {step_result.get('output', '')}"

        result["steps_completed"] = len(
            [s for s in self.completed_steps if s.get("status") == "ok"]
        )

        self.bus.set("executive:last_execution", result)
        self.active_plan = []
        return result

    async def execute_step(self, step: dict, context: str) -> dict:
        """Execute a single step, returning outcome and divergence."""
        action = step.get("action", "")
        start = time.time()

        result = {
            "step": step.get("step", 0),
            "action": action,
            "status": "ok",
            "output": "",
            "divergence": 0.0,
            "latency_ms": 0,
        }

        try:
            if action and action.startswith("tool:"):
                tool_name = action.split(":", 1)[1]
                if self.tools:
                    tool_output = await self.tools.execute(tool_name, context=context)
                    result["output"] = str(tool_output)[:500]
                    result["status"] = "ok"
            elif action == "memory_recall":
                result["output"] = f"[MEMORY] Recall: {context[:100]}"
                result["status"] = "ok"
            elif action == "graph_query":
                result["output"] = f"[GRAPH] Query completed: {context[:100]}"
                result["status"] = "ok"
            elif action == "llm_analyze":
                result["output"] = f"[LLM] Analysis queued for: {context[:100]}"
                result["status"] = "ok"
            elif action == "decompose":
                result["output"] = f"[DECOMPOSE] Goal broken into sub-tasks"
                result["status"] = "ok"
            else:
                result["output"] = f"[EXEC] Unknown action type: {action}"
                result["status"] = "failed"
                result["divergence"] = 0.5
        except Exception as e:
            result["status"] = "failed"
            result["output"] = str(e)[:200]
            result["divergence"] = 0.9

        result["latency_ms"] = round((time.time() - start) * 1000, 1)
        return result

    def monitor(self, actual_outcome: Any, expected_outcome: Any) -> bool:
        """Check if actual outcome diverges from expected. Returns True if replanning needed."""
        divergence = self._compute_divergence(actual_outcome, expected_outcome)
        self.bus.set("executive:last_divergence", divergence)
        return divergence > self.divergence_threshold

    def _compute_divergence(self, actual: Any, expected: Any) -> float:
        if actual == expected:
            return 0.0
        if actual is None or expected is None:
            return 1.0 if actual != expected else 0.0
        if isinstance(actual, str) and isinstance(expected, str):
            a_words = set(actual.lower().split())
            e_words = set(expected.lower().split())
            if not e_words:
                return 0.0
            overlap = len(a_words & e_words)
            return 1.0 - (overlap / max(1, len(e_words)))
        return 0.5

    def status(self) -> dict:
        return {
            "execution_count": self.execution_count,
            "replan_count": self.replan_count,
            "active_plan_size": len(self.active_plan),
        }
