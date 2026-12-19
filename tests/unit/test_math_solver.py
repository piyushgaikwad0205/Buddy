import unittest

from backend.agents.strands_graph import _is_calculus_prompt
from backend.services.math_solver import solve_math_step_by_step


class MathSolverTests(unittest.TestCase):
    def test_equation_quadratic_step_by_step(self) -> None:
        res = solve_math_step_by_step("equation", "x^2 - 5x + 6 = 0")
        self.assertEqual(res["mode"], "equation")
        self.assertEqual(sorted(round(r, 4) for r in res["roots"]), [2.0, 3.0])
        self.assertGreaterEqual(len(res["steps"]), 3)

    def test_derivative_step_by_step(self) -> None:
        res = solve_math_step_by_step("derivative", "x^3 + 2x", a=2.0)
        self.assertEqual(res["mode"], "derivative")
        self.assertAlmostEqual(res["numeric_value"], 14.0, places=4)
        self.assertIn("3*x^2 + 2", res["symbolic_result"])
        self.assertGreaterEqual(len(res["steps"]), 3)

    def test_integral_step_by_step(self) -> None:
        res = solve_math_step_by_step("integral", "x^2", a=0.0, b=3.0)
        self.assertEqual(res["mode"], "integral")
        self.assertAlmostEqual(res["numeric_value"], 9.0, places=4)
        self.assertIn("x^3/3", res["symbolic_result"])
        self.assertGreaterEqual(len(res["steps"]), 3)

    def test_limit_step_by_step(self) -> None:
        res = solve_math_step_by_step("limit", "sin(x)/x", a=0.0)
        self.assertEqual(res["mode"], "limit")
        self.assertAlmostEqual(res["numeric_value"], 1.0, places=4)
        self.assertGreaterEqual(len(res["steps"]), 3)

    def test_prompt_classifier_accuracy(self) -> None:
        self.assertTrue(_is_calculus_prompt("solve x^2 - 5x + 6 = 0"))
        self.assertTrue(_is_calculus_prompt("differentiate x^3 + sin(x)"))
        self.assertTrue(_is_calculus_prompt("integrate x^2 from 0 to 3"))
        self.assertFalse(_is_calculus_prompt("create an API integration monitor"))
        self.assertFalse(_is_calculus_prompt("build a study limit tracker"))


if __name__ == "__main__":
    unittest.main()
