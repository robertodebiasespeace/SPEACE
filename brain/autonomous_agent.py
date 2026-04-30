"""SPEACE Brain — Autonomous Agent.

Self-directed goal generation and deliberation loop. Converts internal needs
into explicit goals, plans, and actions — closing the perception-action loop.

BIOLOGICAL PRINCIPLE: The brainstem's reticular activating system and the
hypothalamus generate homeostatic drives (hunger, thirst, exploration) that
the prefrontal cortex translates into goal-directed behavior. SPEACE mirrors
this: BioCore.needs → AutonomousAgent → Planner → Executive → Action.

Autonomy is a configurable FLAG (off by default). Human input always overrides.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Any


class AutonomousAgent:

    def __init__(self, state_bus, planner, executive, bio_core,
                 safeproactive, config: dict):
        self.bus = state_bus
        self.planner = planner
        self.executive = executive
        self.bio_core = bio_core
        self.safeproactive = safeproactive
        self.config = config.get("planning", {}).get("autonomy", {})
        self.enabled = self.config.get("enabled", False)
        self.idle_generation = self.config.get("idle_goal_generation", True)
        self.human_override = self.config.get("human_override_always", True)
        self.max_concurrent = self.config.get("max_concurrent_goals", 3)

        self.goal_queue: deque[dict] = deque(maxlen=10)
        self.completed_goals: list[dict] = []
        self.deliberation_count = 0
        self._idle_counter = 0

    # ── Goal Generation ──

    def generate_goal(self) -> dict | None:
        """Generate an autonomous goal from internal needs state."""
        if not self.enabled:
            return None

        needs = self.bio_core.needs
        fitness = self.bus.get("fitness", {})
        internal = self.bus.get("internal_state", {})
        goals: list[dict] = []

        # Novelty-seeking
        if needs.get("novelty", 0.5) < 0.4:
            goals.append({
                "description": "Esplora un nuovo dominio di conoscenza",
                "priority": 0.7,
                "source": "need:novelty",
                "type": "exploration",
            })

        # Self-improvement drive
        if needs.get("self_improvement", 0.5) > 0.7:
            goals.append({
                "description": "Ottimizza le performance del sistema cognitivo",
                "priority": 0.8,
                "source": "need:self_improvement",
                "type": "optimization",
            })

        # Energy management
        if needs.get("energy", 0.8) < 0.4:
            goals.append({
                "description": "Esegui pruning energetico e pulizia memoria",
                "priority": 0.9,
                "source": "need:energy",
                "type": "maintenance",
            })

        # Resource alerts from Insula
        alerts = internal.get("alerts", [])
        if alerts:
            goals.append({
                "description": f"Gestisci allerte di sistema: {alerts[0][:100]}",
                "priority": 0.95,
                "source": "insula_alerts",
                "type": "emergency",
            })

        # Fitness decline
        fitness_trend = fitness.get("trend", 0.0)
        if fitness_trend < -0.05:
            goals.append({
                "description": "Auto-diagnostica: fitness in declino, identifica causa",
                "priority": 0.85,
                "source": "fitness_monitor",
                "type": "diagnostic",
            })

        # Proactive consolidation prep
        circadian = self.bus.get("circadian", {})
        if circadian.get("minutes_to_consolidation", 999) < 3:
            goals.append({
                "description": "Prepara la memoria per il prossimo ciclo di consolidamento",
                "priority": 0.75,
                "source": "circadian_proactive",
                "type": "preparation",
            })

        if not goals:
            return None

        # Pick the highest priority goal not already queued
        goals.sort(key=lambda g: g["priority"], reverse=True)
        existing = {g["description"] for g in self.goal_queue}
        for goal in goals:
            if goal["description"] not in existing:
                return goal

        return None

    # ── Deliberation Loop ──

    async def deliberate(self) -> dict:
        """One cycle of the autonomous deliberation loop."""
        self.deliberation_count += 1

        # Push any newly generated goals
        new_goal = self.generate_goal()
        if new_goal and len(self.goal_queue) < self.max_concurrent:
            self.push_goal(new_goal)

        if not self.goal_queue:
            self._idle_counter += 1
            return {"status": "idle", "idle_cycles": self._idle_counter}

        self._idle_counter = 0
        goal = self.goal_queue.popleft()

        result = {
            "deliberation": self.deliberation_count,
            "goal": goal["description"],
            "source": goal.get("source", "unknown"),
            "started_at": time.time(),
        }

        # Plan the goal
        plan_result = await self.planner.plan(goal["description"])
        result["plan"] = plan_result

        # Execute the plan
        exec_result = await self.executive.execute_plan(
            plan_result, goal["description"]
        )
        result["execution"] = exec_result

        # Record completion
        result["completed_at"] = time.time()
        result["duration_ms"] = round(
            (result["completed_at"] - result["started_at"]) * 1000, 1
        )
        self.completed_goals.append(result)
        if len(self.completed_goals) > 50:
            self.completed_goals = self.completed_goals[-50:]

        self.bus.set("autonomous:last_deliberation", result)
        return result

    # ── Goal Queue Management ──

    def push_goal(self, goal: dict):
        goal["created_at"] = time.time()
        self.goal_queue.appendleft(goal)
        self.bus.set("autonomous:goal_queue_size", len(self.goal_queue))

    def pop_goal(self) -> dict | None:
        if self.goal_queue:
            self.bus.set("autonomous:goal_queue_size", len(self.goal_queue))
            return self.goal_queue.popleft()
        return None

    def current_goals(self) -> list[dict]:
        return list(self.goal_queue)

    # ── Run Autonomous Loop ──

    async def run(self):
        """Continuous autonomous loop. Runs in background."""
        self.bus.set("autonomous:running", True)

        while self.enabled:
            circadian_phase = self.bus.get("circadian", {}).get("phase", "active")
            if circadian_phase == "consolidation":
                await asyncio.sleep(10)
                continue

            try:
                await self.deliberate()
            except Exception as e:
                self.bus.set("autonomous:last_error", str(e))

            await asyncio.sleep(5)

    def stop(self):
        self.enabled = False
        self.bus.set("autonomous:running", False)

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "deliberation_count": self.deliberation_count,
            "goals_queued": len(self.goal_queue),
            "goals_completed": len(self.completed_goals),
            "idle_cycles": self._idle_counter,
            "last_goal": self.completed_goals[-1]["goal"]
            if self.completed_goals else None,
        }
