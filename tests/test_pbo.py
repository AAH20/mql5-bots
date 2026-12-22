"""PBO properties. A statistic that cannot separate signal from noise is not a gate.

The two fixtures are constructed so the ANSWER is known independent of the implementation:
one cell that dominates every block must never be "overfit" (PBO = 0), and a field of pure
noise must sit near a coin flip.
"""
import math

import pytest

from mql5bots.analysis.pbo import block_sums, cscv_pbo


def _lcg(seed=12345):
    state = [seed]

    def nxt():
        state[0] = (1103515245 * state[0] + 12345) % (2 ** 31)
        return state[0] / float(2 ** 31)
    return nxt


def test_a_dominant_cell_is_never_called_overfit():
    # cell 0 earns +1 in every one of 28 periods; the rest earn ~0 with noise
    rnd = _lcg()
    matrix = [[1.0] * 28]
    for _ in range(39):
        matrix.append([rnd() * 0.1 for _ in range(28)])
    assert cscv_pbo(matrix, n_blocks=7) == pytest.approx(0.0)


def test_a_field_of_noise_sits_near_a_coin_flip():
    rnd = _lcg(999)
    matrix = [[rnd() for _ in range(28)] for _ in range(60)]
    pbo = cscv_pbo(matrix, n_blocks=7)
    assert pbo is not None
    assert 0.1 < pbo < 0.9          # not degenerate in either direction


def test_the_block_sums_recover_the_total():
    row = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
    blocks, S = block_sums([row], 7)
    assert S == 7
    assert sum(blocks[0]) == pytest.approx(sum(row))


def test_too_few_periods_is_not_measured():
    assert cscv_pbo([[1.0, 2.0]], n_blocks=7) is None


def test_a_single_cell_is_not_measured():
    assert cscv_pbo([[1.0] * 28], n_blocks=7) is None


def test_an_empty_matrix_is_not_measured():
    assert cscv_pbo([], n_blocks=7) is None
