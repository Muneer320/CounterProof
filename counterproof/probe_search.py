"""Bounded development alternatives using the shared adaptive pricing engine.

Only the multiplier differs. Firm-bid handling, maximum probe count, policy
validation, basket rescue and final-quote cushioning are inherited unchanged.
"""
from .adaptive import AdaptiveSeller


class TripleProbeSeller(AdaptiveSeller):
    """Triple the initially authorized uplift, capped by the preceding ask."""
    probe_multiplier = 3


class QuadProbeSeller(AdaptiveSeller):
    """Quadruple the initially authorized uplift, capped by the preceding ask."""
    probe_multiplier = 4
