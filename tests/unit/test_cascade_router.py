import unittest

from backend.agents.cascade_router import resolve_cascade_tier1
from backend.schemas.agents import ComponentType


class CascadeRouterTests(unittest.TestCase):
    def test_angle_of_banking_resolves_sub_50ms_deterministic_simulator(self) -> None:
        result = resolve_cascade_tier1("simulate angle of banking in canvas")
        self.assertIsNotNone(result)
        assert result is not None
        spec, telemetry = result
        self.assertEqual(telemetry.engine, "deterministic-cascade")
        self.assertEqual(telemetry.lane, "interactive_simulator")
        self.assertLess(telemetry.latency_ms, 50.0)
        types = [c.type for c in spec.component_definitions]
        self.assertIn(ComponentType.INTERACTIVE_SIMULATOR, types)
        self.assertNotIn(ComponentType.THREE_SCENE, types)

    def test_all_physics_simulator_presets_compile_under_50ms(self) -> None:
        for prompt in (
            "explain me angle of banking simulator",
            "simulate ohm's law voltage and resistance",
            "snell's law refraction critical angle",
            "ideal gas law PV = nRT simulator",
        ):
            result = resolve_cascade_tier1(prompt)
            self.assertIsNotNone(result, f"Expected Tier-1 hit for: {prompt}")
            assert result is not None
            _, telemetry = result
            self.assertLess(telemetry.latency_ms, 50.0)

    def test_unrelated_prompts_do_not_hijack_tier1(self) -> None:
        for prompt in (
            "make a simple todo checklist app",
            "visualize human heart in 3d",
            "write python code for merge sort",
        ):
            self.assertIsNone(resolve_cascade_tier1(prompt))


if __name__ == "__main__":
    unittest.main()
