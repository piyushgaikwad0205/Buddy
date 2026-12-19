"""Automated Tests A-H against the REAL backend SimulationEngine (zero mocks)."""

import math
import unittest

from backend.services.simulation_engine import (
    execute_simulation_operation,
    list_registered_operations,
)


class SimulationEngineTests(unittest.TestCase):
    def test_registered_operations_present(self) -> None:
        ops = set(list_registered_operations())
        expected = {
            "two_sum.solve",
            "sorting.merge_sort",
            "physics.projectile_motion",
            "electrical.rc_circuit",
            "civil.simply_supported_beam",
            "mechanical.pendulum",
            "chemistry.stoichiometry",
            "biology.logistic_growth",
        }
        self.assertTrue(expected.issubset(ops))

    # Test A1: Two Sum (no valid pair)
    def test_a_two_sum_no_solution(self) -> None:
        res = execute_simulation_operation(
            "two_sum.solve", {"array": [1, 2, 5, 8, 9, 6], "target": 21}
        )
        self.assertEqual(res.status, "completed")
        self.assertFalse(res.metrics["found"])
        self.assertIsNone(res.metrics["indices"])
        self.assertEqual(res.metrics["array"], [1, 2, 5, 8, 9, 6])
        self.assertIn("No valid pair", res.summary)

    # Test A2: Two Sum (valid pair)
    def test_a_two_sum_found(self) -> None:
        res = execute_simulation_operation(
            "two_sum.solve", {"array": [2, 7, 11, 15], "target": 9}
        )
        self.assertTrue(res.metrics["found"])
        self.assertEqual(res.metrics["indices"], [0, 1])
        self.assertEqual(res.metrics["values"], [2, 7])
        self.assertTrue(any(e.event_type == "found" for e in res.events))

    # Test B: Merge Sort with real comparison & merge events
    def test_b_merge_sort(self) -> None:
        res = execute_simulation_operation(
            "sorting.merge_sort", {"array": [38, 27, 43, 3, 9, 82, 10]}
        )
        self.assertEqual(res.metrics["sorted"], [3, 9, 10, 27, 38, 43, 82])
        self.assertGreater(res.metrics["comparisons"], 0)
        self.assertGreater(res.metrics["merges"], 0)
        self.assertTrue(any(e.event_type == "comparison" for e in res.events))
        self.assertTrue(any(e.event_type == "merge" for e in res.events))

    # Test C: Projectile Motion kinematics
    def test_c_projectile_motion(self) -> None:
        res = execute_simulation_operation(
            "physics.projectile_motion", {"velocity": 20, "angle": 45, "gravity": 9.81}
        )
        expected_range = (20**2 * math.sin(math.radians(90))) / 9.81
        self.assertAlmostEqual(res.metrics["range_m"], expected_range, places=1)
        self.assertGreater(len(res.series["trajectory"]), 20)
        self.assertTrue(any(e.event_type == "position_updated" for e in res.events))

    # Test D: RC Charging Circuit
    def test_d_rc_circuit(self) -> None:
        res = execute_simulation_operation(
            "electrical.rc_circuit", {"voltage": 5, "resistance": 1000, "capacitance_uf": 100}
        )
        self.assertAlmostEqual(res.metrics["tau_s"], 0.1, places=4)
        self.assertAlmostEqual(res.metrics["initial_current_ma"], 5.0, places=3)
        self.assertAlmostEqual(res.metrics["voltage_at_1tau_v"], 5 * (1 - math.exp(-1)), places=2)
        self.assertGreater(len(res.series["voltage"]), 20)
        self.assertGreater(len(res.series["current"]), 20)
        self.assertTrue(len(res.warnings) > 0)

    # Test E: Simply Supported Beam statics
    def test_e_simply_supported_beam(self) -> None:
        res = execute_simulation_operation(
            "civil.simply_supported_beam", {"length": 6, "load": 10, "load_position": 3}
        )
        self.assertAlmostEqual(res.metrics["reaction_a_kn"], 5.0, places=3)
        self.assertAlmostEqual(res.metrics["reaction_b_kn"], 5.0, places=3)
        self.assertAlmostEqual(res.metrics["max_moment_knm"], 15.0, places=3)
        self.assertGreater(len(res.series["shear"]), 20)
        self.assertGreater(len(res.series["moment"]), 20)
        self.assertTrue(len(res.warnings) > 0)

    # Test F: Mechanical Pendulum (RK4)
    def test_f_pendulum(self) -> None:
        res = execute_simulation_operation(
            "mechanical.pendulum", {"length": 1.5, "gravity": 9.81, "amplitude_deg": 30, "damping": 0.05}
        )
        expected_period = 2 * math.pi * math.sqrt(1.5 / 9.81)
        self.assertAlmostEqual(res.metrics["period_s"], expected_period, places=2)
        self.assertGreater(len(res.series["angle"]), 20)

    # Test G: Chemistry Stoichiometry (2 H2 + O2 -> 2 H2O)
    def test_g_stoichiometry(self) -> None:
        res = execute_simulation_operation(
            "chemistry.stoichiometry", {"h2_moles": 4, "o2_moles": 3}
        )
        self.assertEqual(res.metrics["limiting_reagent"], "H2")
        self.assertAlmostEqual(res.metrics["h2o_moles"], 4.0, places=3)

    # Test H: Biology Logistic Growth
    def test_h_logistic_growth(self) -> None:
        res = execute_simulation_operation(
            "biology.logistic_growth", {"initial_population": 10, "growth_rate": 0.35, "carrying_capacity": 500, "duration": 30}
        )
        self.assertLessEqual(res.metrics["final_population"], 500.0)
        self.assertGreater(res.metrics["final_population"], 450.0)
        self.assertGreater(len(res.series["population"]), 20)

    def test_rejects_unknown_operation(self) -> None:
        with self.assertRaises(KeyError):
            execute_simulation_operation("fake.nonexistent", {})


if __name__ == "__main__":
    unittest.main()
