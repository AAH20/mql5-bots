"""The exact Sharpe each DCC phase signal would have needed to clear the deflated-Sharpe gate.

The gate's condition is Phi(z) >= 0.97. Phi is monotone in the Sharpe, so for each signal's
own recorded (n_trials, trial variance, sample length, skew, raw kurtosis) there is exactly one
Sharpe that sits on the 0.97 contour. This module solves for it by bisection on the deflated
Sharpe ITSELF -- signalterm's function, called with the signal's own inputs. No approximation,
no reimplementation of the statistic.

A `None` from the statistic anywhere means NOT MEASURED: the solver returns None rather than
inventing a root. A target the bracket never reaches is also None -- the honest answer to
"what value would be needed" is "none exists in this parameterisation", not a boundary value.
"""
from typing import Callable, Optional

TARGET_PHI = 0.97
__all__ = ["solve_required_sharpe", "TARGET_PHI"]


def solve_required_sharpe(phi_of_sharpe: Callable[[float], Optional[float]],
                          target: float = TARGET_PHI,
                          lo: float = -50.0, hi: float = 50.0,
                          tol: float = 1e-9) -> Optional[float]:
    """Bisect for the Sharpe whose deflated probability equals ``target``.

    Returns None when the statistic cannot be evaluated at either end, when the target lies
    outside the bracket's reach, or when the function is not increasing across the bracket.
    """
    if not 0.0 < target < 1.0:
        return None
    f_lo = phi_of_sharpe(lo)
    f_hi = phi_of_sharpe(hi)
    if f_lo is None or f_hi is None:
        return None
    if not (f_lo <= target <= f_hi):
        return None               # unreachable inside the bracket

    a, b = lo, hi
    fa = f_lo
    for _ in range(200):
        m = 0.5 * (a + b)
        fm = phi_of_sharpe(m)
        if fm is None:
            return None
        if abs(fm - target) <= tol or (b - a) <= tol:
            return m
        if fm < target:
            a, fa = m, fm
        else:
            b = m
    return 0.5 * (a + b)
