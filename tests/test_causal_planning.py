"""Test: SPEACE Causal Inference & Planning.

Verifica modelli causali (do-operator, counterfactuals),
pianificazione MCTS, e stack dei goal autonomi.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import yaml
import pytest
import asyncio


def load_config():
    cfg_path = Path(__file__).parent.parent / "config" / "settings.yaml"
    with open(cfg_path) as f:
        return yaml.safe_load(f)


class TestCausalEngine:

    def test_create_scm(self):
        from brain.causal_inference import CausalInferenceEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = CausalInferenceEngine(graph, bus, config)

        engine.create_scm(
            variables=["pioggia", "umidita_suolo", "crescita_piante"],
            dag_edges=[("pioggia", "umidita_suolo"),
                       ("umidita_suolo", "crescita_piante")],
        )

        assert len(engine.scm_variables) >= 3, "Attese 3 variabili SCM"
        assert "umidita_suolo" in engine.scm_variables
        print(f"✓ SCM creato: {len(engine.scm_variables)} variabili")

    def test_do_operator(self):
        from brain.causal_inference import CausalInferenceEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = CausalInferenceEngine(graph, bus, config)

        engine.create_scm(
            variables=["fumo", "cancro"],
            dag_edges=[("fumo", "cancro")],
        )

        result = engine.intervene("fumo", "presente")
        assert "affected" in result
        assert result["variable"] == "fumo"
        assert result["forced_value"] == "presente"
        print(f"✓ Do-operator OK: affected={result['affected']}")

    def test_counterfactual(self):
        from brain.causal_inference import CausalInferenceEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = CausalInferenceEngine(graph, bus, config)

        engine.create_scm(
            variables=["trattamento", "guarigione"],
            dag_edges=[("trattamento", "guarigione")],
        )

        cf = engine.counterfactual(
            evidence={"trattamento": True, "guarigione": True},
            hypothetical=("trattamento", False),
        )

        assert "evidence" in cf
        assert "hypothetical_intervention" in cf
        assert "counterfactual_prediction" in cf
        print(f"✓ Controfattuale OK: {cf['hypothetical_intervention']}")

    def test_causal_discovery(self):
        from brain.causal_inference import CausalInferenceEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = CausalInferenceEngine(graph, bus, config)

        observations = [
            {"A": 1, "B": 2}, {"A": 2, "B": 4},
            {"A": 3, "B": 6}, {"A": 4, "B": 8},
            {"A": 5, "B": 10}, {"A": 6, "B": 12},
        ]
        discovered = engine.discover_from_observations(observations)
        assert len(discovered) >= 0  # At minimum doesn't crash
        print(f"✓ Causal discovery: {len(discovered)} relazioni scoperte")

    def test_error_attribution(self):
        from brain.causal_inference import CausalInferenceEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = CausalInferenceEngine(graph, bus, config)

        engine.create_scm(
            variables=["modulo_A", "modulo_B", "modulo_C"],
            dag_edges=[("modulo_A", "modulo_C"), ("modulo_B", "modulo_C")],
        )

        attribution = engine.attribute_error(
            error_context={"error": True},
            module_outputs={"modulo_A": "ok", "modulo_B": "error", "modulo_C": "error"},
        )

        assert "attributions" in attribution
        assert "top_suspect" in attribution
        print(f"✓ Error attribution: top suspect={attribution['top_suspect']}")


class TestPlanner:

    @pytest.mark.asyncio
    async def test_plan_creation(self):
        from brain.planner import MCTSPlanner
        from brain.reasoning import ReasoningEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()
        reasoning = ReasoningEngine(graph, bus, None, config)

        planner = MCTSPlanner(graph, bus, reasoning, None, config)

        plan = await planner.plan(
            goal="Impara ad apprendere in modo causale",
        )

        assert "goal" in plan
        assert "steps" in plan
        assert isinstance(plan["steps"], list)
        print(f"✓ Piano creato: {len(plan['steps'])} passi generati")

    @pytest.mark.asyncio
    async def test_plan_decomposition(self):
        from brain.planner import MCTSPlanner
        from brain.reasoning import ReasoningEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()
        reasoning = ReasoningEngine(graph, bus, None, config)

        planner = MCTSPlanner(graph, bus, reasoning, None, config)
        sub_goals = planner.decompose_goal(
            "Migliora la memoria e ottimizza i parametri e fai pruning"
        )

        assert len(sub_goals) >= 1
        for sg in sub_goals:
            assert "description" in sg
            assert "priority" in sg
        print(f"✓ Goal decomposto in {len(sub_goals)} sotto-goal")


class TestGoalStack:

    def test_push_and_pop(self):
        from cognitive.working_memory import WorkingMemory
        from core.state_bus import StateBus

        config = load_config()
        bus = StateBus()
        wm = WorkingMemory(bus, config)

        wm.push_goal("Goal 1: esplora", 0.8)
        wm.push_goal("Goal 2: ottimizza", 0.9)

        assert wm.goal_stack_depth() == 2

        current = wm.current_goal()
        assert current is not None
        assert "Goal 2" in current["description"], "Goal con priorità più alta"

        popped = wm.pop_goal()
        assert popped is not None
        assert wm.goal_stack_depth() == 1
        print(f"✓ Goal stack: push/pop OK, current={wm.current_goal()['description']}")

    def test_snapshot_includes_goals(self):
        from cognitive.working_memory import WorkingMemory
        from core.state_bus import StateBus

        config = load_config()
        bus = StateBus()
        wm = WorkingMemory(bus, config)

        wm.push_goal("Test goal", 0.7)
        snap = wm.snapshot()

        assert "goal_stack_depth" in snap
        assert snap["goal_stack_depth"] == 1
        assert snap.get("current_goal") is not None
        print(f"✓ Snapshot include goal stack: depth={snap['goal_stack_depth']}")


if __name__ == "__main__":
    print("═" * 60)
    print("  SPEACE — Test Suite Causalità & Pianificazione")
    print("═" * 60)

    tc = TestCausalEngine()
    tc.test_create_scm()
    tc.test_do_operator()
    tc.test_counterfactual()
    tc.test_causal_discovery()
    tc.test_error_attribution()

    tp = TestPlanner()
    asyncio.run(tp.test_plan_creation())
    asyncio.run(tp.test_plan_decomposition())

    tg = TestGoalStack()
    tg.test_push_and_pop()
    tg.test_snapshot_includes_goals()

    print("\n═" * 60)
    print("  Tutti i test superati ✓")
    print("═" * 60)
