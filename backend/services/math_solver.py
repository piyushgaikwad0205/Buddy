"""Real symbolic & step-by-step math / calculus solver powered by SymPy."""

from __future__ import annotations

import math
import re
from typing import Any, Literal

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

SolverMode = Literal["equation", "limit", "derivative", "integral"]

_TRANSFORMS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)
_X = sp.Symbol("x")
_LOCAL_DICT: dict[str, Any] = {
    "x": _X,
    "pi": sp.pi,
    "e": sp.E,
    "ln": sp.log,
    "log": lambda v: sp.log(v, 10),
    "sqrt": sp.sqrt,
    "abs": sp.Abs,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "tanh": sp.tanh,
    "exp": sp.exp,
}


def _clean_math_text(raw: str) -> str:
    text = raw.strip()
    text = text.replace("²", "^2").replace("³", "^3").replace("×", "*").replace("÷", "/")
    text = text.replace("−", "-")
    return text


def _fmt_sym(expr: Any) -> str:
    return str(expr).replace("**", "^")


def _fmt_num(val: float) -> str:
    if not math.isfinite(val):
        return "Undefined"
    if abs(val) < 1e-10:
        return "0"
    return f"{val:.6g}"


def _parse_single_expr(raw: str) -> sp.Expr:
    cleaned = _clean_math_text(raw)
    if not cleaned:
        raise ValueError("Expression must not be empty.")
    parsed = parse_expr(cleaned, local_dict=_LOCAL_DICT, transformations=_TRANSFORMS)
    # Normalize any non-x single free symbol (e.g. t, y, n) to x so solver works uniformly
    free = [s for s in parsed.free_symbols if s != _X]
    if len(free) == 1:
        parsed = parsed.subs(free[0], _X)
    elif len(free) > 1:
        raise ValueError(f"Use a single variable (found: {', '.join(str(s) for s in free)}).")
    return parsed


def solve_math_step_by_step(
    mode: str,
    expr_str: str,
    a: float = 0.0,
    b: float = 12.0,
) -> dict[str, Any]:
    """Compute real symbolic + numeric solutions and verifiable step-by-step derivations."""
    cleaned = _clean_math_text(expr_str)
    resolved_mode = mode.lower().strip()
    if "=" in cleaned:
        resolved_mode = "equation"
    if resolved_mode not in {"equation", "limit", "derivative", "integral"}:
        resolved_mode = "equation"

    steps: list[dict[str, str]] = []

    if resolved_mode == "equation":
        if "=" in cleaned:
            parts = cleaned.split("=", 1)
            lhs = _parse_single_expr(parts[0])
            rhs = _parse_single_expr(parts[1])
            standard = sp.simplify(lhs - rhs)
            steps.append(
                {
                    "title": "Rewrite in standard form f(x) = 0",
                    "math": f"{_fmt_sym(lhs)} = {_fmt_sym(rhs)}   ⇒   {_fmt_sym(standard)} = 0",
                    "detail": "Move all right-hand terms to the left side.",
                }
            )
        else:
            standard = _parse_single_expr(cleaned)
            steps.append(
                {
                    "title": "Set equation to zero",
                    "math": f"{_fmt_sym(standard)} = 0",
                    "detail": "Solve for values of x where f(x) = 0.",
                }
            )

        factored = sp.factor(standard)
        if factored != standard:
            steps.append(
                {
                    "title": "Factor / simplify expression",
                    "math": f"{_fmt_sym(factored)} = 0",
                    "detail": "Factoring reveals individual root factors.",
                }
            )

        if standard.is_polynomial(_X):
            poly = sp.Poly(standard, _X)
            deg = poly.degree()
            if deg == 2:
                ca, cb, cc = poly.all_coeffs()
                disc = sp.simplify(cb**2 - 4 * ca * cc)
                steps.append(
                    {
                        "title": "Compute quadratic discriminant Δ = b² − 4ac",
                        "math": f"a = {_fmt_sym(ca)}, b = {_fmt_sym(cb)}, c = {_fmt_sym(cc)}   ⇒   Δ = {_fmt_sym(disc)}",
                        "detail": "Apply x = (-b ± √Δ) / (2a).",
                    }
                )
            elif deg == 1:
                ca, cb = poly.all_coeffs()
                steps.append(
                    {
                        "title": "Isolate variable x",
                        "math": f"{_fmt_sym(ca)}·x = {_fmt_sym(-cb)}   ⇒   x = {_fmt_sym(sp.simplify(-cb / ca))}",
                        "detail": "Linear equation solved directly.",
                    }
                )

        raw_solutions = sp.solve(standard, _X)
        real_roots: list[float] = []
        sol_strs: list[str] = []
        for sol in raw_solutions[:8]:
            sol_strs.append(_fmt_sym(sol))
            try:
                cval = complex(sol.evalf())
                if abs(cval.imag) < 1e-8 and math.isfinite(cval.real):
                    real_roots.append(float(cval.real))
            except Exception:
                pass

        if not sol_strs:
            # Numeric fallback via nsolve around a
            try:
                num_sol = sp.nsolve(standard, _X, a)
                rval = float(sp.re(num_sol))
                sol_strs.append(_fmt_num(rval))
                real_roots.append(rval)
            except Exception:
                pass

        symbolic_result = ", ".join(f"x = {s}" for s in sol_strs) if sol_strs else "No closed-form roots found"
        steps.append(
            {
                "title": "Exact & numeric roots",
                "math": symbolic_result,
                "detail": (
                    f"Real roots on graph: {', '.join(_fmt_num(r) for r in real_roots)}"
                    if real_roots
                    else "No real x-intercepts found."
                ),
            }
        )
        return {
            "mode": "equation",
            "normalized_expr": _fmt_sym(standard),
            "symbolic_result": symbolic_result,
            "numeric_value": real_roots[0] if real_roots else None,
            "roots": real_roots,
            "steps": steps,
        }

    f = _parse_single_expr(cleaned)

    if resolved_mode == "derivative":
        steps.append(
            {
                "title": "Identify function to differentiate",
                "math": f"f(x) = {_fmt_sym(f)}",
                "detail": "Apply differentiation rules with respect to x.",
            }
        )
        terms = sp.Add.make_args(sp.expand(f)) if len(sp.Add.make_args(f)) <= 6 else [f]
        if len(terms) > 1:
            term_lines = [f"d/dx({_fmt_sym(t)}) = {_fmt_sym(sp.diff(t, _X))}" for t in terms]
            steps.append(
                {
                    "title": "Differentiate term by term (Sum & Power/Chain rules)",
                    "math": "  |  ".join(term_lines),
                    "detail": "Differentiate each additive term independently.",
                }
            )
        df = sp.simplify(sp.diff(f, _X))
        d2f = sp.simplify(sp.diff(df, _X))
        steps.append(
            {
                "title": "Simplified first & second derivatives",
                "math": f"f'(x) = {_fmt_sym(df)}    |    f''(x) = {_fmt_sym(d2f)}",
                "detail": "Combine terms into canonical symbolic form.",
            }
        )
        fa_val = float(sp.N(f.subs(_X, a)))
        dfa_val = float(sp.N(df.subs(_X, a)))
        steps.append(
            {
                "title": f"Evaluate slope & tangent line at x = {_fmt_num(a)}",
                "math": f"f({_fmt_num(a)}) = {_fmt_num(fa_val)},   f'({_fmt_num(a)}) = {_fmt_num(dfa_val)}",
                "detail": f"Tangent line: y = {_fmt_num(dfa_val)}·(x - {_fmt_num(a)}) + {_fmt_num(fa_val)}",
            }
        )
        return {
            "mode": "derivative",
            "normalized_expr": _fmt_sym(f),
            "symbolic_result": f"f'(x) = {_fmt_sym(df)}",
            "numeric_value": dfa_val if math.isfinite(dfa_val) else None,
            "roots": [],
            "steps": steps,
        }

    if resolved_mode == "integral":
        steps.append(
            {
                "title": "Identify integrand",
                "math": f"∫ ({_fmt_sym(f)}) dx   over [{_fmt_num(a)}, {_fmt_num(b)}]",
                "detail": "Compute symbolic antiderivative F(x), then evaluate F(b) − F(a).",
            }
        )
        terms = sp.Add.make_args(sp.expand(f)) if len(sp.Add.make_args(f)) <= 6 else [f]
        if len(terms) > 1:
            term_lines = [f"∫({_fmt_sym(t)})dx = {_fmt_sym(sp.integrate(t, _X))}" for t in terms]
            steps.append(
                {
                    "title": "Integrate term by term",
                    "math": "  |  ".join(term_lines),
                    "detail": "Linearity of integration: ∫(u + v)dx = ∫u dx + ∫v dx.",
                }
            )
        antideriv = sp.integrate(f, _X)
        has_symbolic = not antideriv.has(sp.Integral)
        if has_symbolic:
            steps.append(
                {
                    "title": "Antiderivative F(x)",
                    "math": f"F(x) = {_fmt_sym(antideriv)} + C",
                    "detail": "Symbolic indefinite integral.",
                }
            )
            fb_sym = antideriv.subs(_X, b)
            fa_sym = antideriv.subs(_X, a)
            def_val = float(sp.N(fb_sym - fa_sym))
            steps.append(
                {
                    "title": "Fundamental Theorem of Calculus: F(b) − F(a)",
                    "math": f"F({_fmt_num(b)}) − F({_fmt_num(a)}) = {_fmt_num(def_val)}",
                    "detail": f"Exact definite integral over [{_fmt_num(a)}, {_fmt_num(b)}].",
                }
            )
            sym_res = f"F(x) = {_fmt_sym(antideriv)} + C   (∫ = {_fmt_num(def_val)})"
        else:
            def_val = float(sp.N(sp.Integral(f, (_X, a, b))))
            steps.append(
                {
                    "title": "Numerical quadrature (non-elementary antiderivative)",
                    "math": f"∫[{_fmt_num(a)} → {_fmt_num(b)}] ({_fmt_sym(f)}) dx ≈ {_fmt_num(def_val)}",
                    "detail": "No elementary closed-form antiderivative; evaluated numerically.",
                }
            )
            sym_res = f"∫ ≈ {_fmt_num(def_val)}"
        return {
            "mode": "integral",
            "normalized_expr": _fmt_sym(f),
            "symbolic_result": sym_res,
            "numeric_value": def_val if math.isfinite(def_val) else None,
            "roots": [],
            "steps": steps,
        }

    # Limit
    steps.append(
        {
            "title": f"Target limit as x → {_fmt_num(a)}",
            "math": f"lim (x → {_fmt_num(a)}) [{_fmt_sym(f)}]",
            "detail": "Check direct substitution, then compute left-hand and right-hand limits.",
        }
    )
    direct = f.subs(_X, a)
    steps.append(
        {
            "title": "Direct substitution test",
            "math": f"f({_fmt_num(a)}) = {_fmt_sym(direct)}",
            "detail": "If undefined or indeterminate (0/0), evaluate directional limits.",
        }
    )
    lhl = sp.limit(f, _X, a, dir="-")
    rhl = sp.limit(f, _X, a, dir="+")
    exists = sp.simplify(lhl - rhl) == 0
    steps.append(
        {
            "title": "Left-hand & Right-hand limits",
            "math": f"LHL = {_fmt_sym(lhl)}   |   RHL = {_fmt_sym(rhl)}",
            "detail": "Two-sided limit exists if and only if LHL = RHL." if exists else "LHL ≠ RHL, so the two-sided limit does not exist.",
        }
    )
    num_val: float | None = None
    if exists and lhl.is_number:
        try:
            fv = float(sp.N(lhl))
            if math.isfinite(fv):
                num_val = fv
        except Exception:
            pass
    sym_res = f"lim = {_fmt_sym(lhl)}" if exists else "Does Not Exist (LHL ≠ RHL)"
    return {
        "mode": "limit",
        "normalized_expr": _fmt_sym(f),
        "symbolic_result": sym_res,
        "numeric_value": num_val,
        "roots": [],
        "steps": steps,
    }
