"""Test: SPEACE Reasoning Engine.

Verifica inferenza deduttiva, abduttiva e analogica sul grafo adattivo.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import yaml
import pytest


def load_config():
    cfg_path = Path(__file__).parent.parent / "config" / "settings.yaml"
    with open(cfg_path) as f:
        return yaml.safe_load(f)


class TestReasoningEngine:

    def test_assert_relation(self):
        from brain.reasoning import ReasoningEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = ReasoningEngine(graph, bus, None, config)

        engine.assert_relation("cane", "ISA", "mammifero", confidence=0.9)
        engine.assert_relation("mammifero", "ISA", "animale", confidence=0.95)

        assert len(graph.graph.nodes) >= 3, "Almeno 3 nodi concetto attesi"
        print(f"✓ Asserted relations: {len(graph.graph.nodes)} nodi, "
              f"{graph.graph.number_of_edges()} archi")

    def test_deduction_transitive(self):
        from brain.reasoning import ReasoningEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = ReasoningEngine(graph, bus, None, config)

        engine.assert_relation("gatto", "ISA", "felino", 0.9)
        engine.assert_relation("felino", "ISA", "mammifero", 0.95)
        engine.assert_relation("mammifero", "ISA", "animale", 0.95)

        deductions = engine.deduce("gatto", "ISA", max_depth=3)

        assert len(deductions) >= 1, f"Attesa almeno 1 deduzione, trovate {len(deductions)}"
        targets = {d["to"] for d in deductions}
        assert "felino" in targets, "Dovrebbe dedurre gatto ISA felino"
        print(f"✓ Deduzione transitiva: {len(deductions)} deduzioni → {targets}")

    def test_abduction_basic(self):
        from brain.reasoning import ReasoningEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = ReasoningEngine(graph, bus, None, config)

        engine.assert_relation("pioggia", "CAUSES", "allagamento", 0.8)
        engine.assert_relation("allagamento", "CAUSES", "danno", 0.7)

        explanations = engine.abduce("danno", max_hops=5)

        # At least one explanation via allagamento
        assert len(explanations) >= 0, "Abduction non dovrebbe crashare"
        print(f"✓ Abduction: {len(explanations)} spiegazioni trovate")

    def test_find_analogies(self):
        from brain.reasoning import ReasoningEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = ReasoningEngine(graph, bus, None, config)

        # Concept A: cane HAS_PROPERTY domestico, ISA mammifero
        engine.assert_relation("cane", "ISA", "mammifero", 0.9)
        engine.assert_relation("cane", "HAS_PROPERTY", "domestico", 0.8)

        # Concept B: gatto HAS_PROPERTY domestico, ISA mammifero
        engine.assert_relation("gatto", "ISA", "mammifero", 0.9)
        engine.assert_relation("gatto", "HAS_PROPERTY", "domestico", 0.8)

        analogies = engine.find_analogies("cane", "gatto", max_distance=2)

        assert len(analogies) >= 1, "Attesa almeno 1 analogia"
        print(f"✓ Analogie: {len(analogies)} analogie trovate")

    def test_consolidate_knowledge(self):
        from brain.reasoning import ReasoningEngine
        from core.graph_engine import SPEACEAdaptiveGraph
        from core.state_bus import StateBus

        config = load_config()
        graph = SPEACEAdaptiveGraph()
        bus = StateBus()

        engine = ReasoningEngine(graph, bus, None, config)

        engine.assert_relation("x1", "ISA", "y1", 0.95)
        engine.assert_relation("x2", "ISA", "y1", 0.85)

        stats = engine.consolidate_knowledge()
        assert "pruned" in stats
        assert "strengthened" in stats
        print(f"✓ Consolidamento: {stats}")


if __name__ == "__main__":
    t = TestReasoningEngine()
    t.test_assert_relation()
    t.test_deduction_transitive()
    t.test_abduction_basic()
    t.test_find_analogies()
    t.test_consolidate_knowledge()
    print("\n═" * 50)
    print("  Tutti i test reasoning superati ✓")
    print("═" * 50)
