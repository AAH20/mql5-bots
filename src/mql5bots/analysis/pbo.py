"""Probability of Backtest Overfitting (CSCV), pure standard library.

Bailey, Borwein, Lopez de Prado & Zhu: split the observation window into S contiguous blocks,
take every balanced IS/OOS partition, pick the best cell in-sample, and record where that cell
lands out-of-sample. PBO is the share of partitions in which the in-sample winner falls at or
below the median out-of-sample -- i.e. how often the search selects noise.

The point of computing it here rather than trusting a number: the fleet's sweeps choose a maximum
over thousands of cells. PBO is the statistic that says whether that maximum would have survived
on data it was not chosen from.

Only partitioning needs to be fast, so block sums are precomputed once and every split is an
addition over integers. S is capped by the number of blocks the window supports.
"""
from typing import Optional, Sequence

__all__ = ["block_sums", "cscv_pbo", "partitions"]


def block_sums(matrix: Sequence[Sequence[float]], n_blocks: int):
    """Sum each cell's returns inside each contiguous block. Returns (blocks, n_used)."""
    if not matrix:
        return [], 0
    n_periods = len(matrix[0])
    if n_blocks < 2 or n_periods < n_blocks:
        return [], 0
    edges = [round(i * n_periods / float(n_blocks)) for i in range(n_blocks + 1)]
    # every block must hold at least one period, or the split is not balanced
    for i in range(n_blocks):
        if edges[i + 1] <= edges[i]:
            return [], 0
    out = []
    for row in matrix:
        out.append([sum(row[edges[i]:edges[i + 1]]) for i in range(n_blocks)])
    return out, n_blocks


def partitions(n_items: int, k: int):
    """Every k-subset of range(n_items), as tuples. C(7,3)=35, C(8,4)=70."""
    from itertools import combinations
    return list(combinations(range(n_items), k))


def cscv_pbo(matrix: Sequence[Sequence[float]], n_blocks: int = 7) -> Optional[float]:
    """Probability that the in-sample best cell is at or below median out-of-sample.

    None when the matrix cannot support a balanced split (too few periods or cells), because an
    uncomputable PBO is NOT MEASURED and must never be reported as 0.
    """
    blocks, S = block_sums(matrix, n_blocks)
    n_cells = len(blocks)
    if n_cells < 2 or S < 4:
        return None
    k = S // 2
    splits = partitions(S, k)
    if not splits:
        return None
    below = 0
    for is_idx in splits:
        is_set = set(is_idx)
        oos_idx = [i for i in range(S) if i not in is_set]
        best_cell, best_is = -1, None
        for c in range(n_cells):
            b = blocks[c]
            is_sum = sum(b[i] for i in is_idx)
            if best_is is None or is_sum > best_is:
                best_is, best_cell = is_sum, c
        # out-of-sample performance of every cell, and the winner's rank among them
        oos = [sum(blocks[c][i] for i in oos_idx) for c in range(n_cells)]
        target = oos[best_cell]
        rank = sum(1 for v in oos if v < target)
        # "at or below the median" -- an even cell count makes the median a boundary, so the
        # strict half is used and ties against the median count as below
        if rank < len(oos) / 2.0:
            below += 1
    return below / float(len(splits))
