"""GTM layer: ICP attraction index, time to parallel contracts, growth-rate model.

Everything in this package is ILLUSTRATIVE planning arithmetic unless a fact is
explicitly cited to a file on disk. There are no live listings and no sales.
"""
from .icp import (  # noqa: F401
    ATTRACTION_WEIGHTS,
    ICPS,
    MARKET_COMMISSION_RATE,
    MARKET_MIN_PRICE_USD,
    PRODUCTS,
    attraction_index,
    product_by_id,
    rank_icps,
)
from .pipeline import capacity_table, parallel_vs_serial, time_to_contracts  # noqa: F401
from .growth import project  # noqa: F401
