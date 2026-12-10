"""Expose consolidated rule findings from parsing.evaluate_rules without duplicating logic."""
from parsing import evaluate_rules


def extract_findings(events):
    """Return structured rule findings matching the exact observations consumed by the model."""
    return evaluate_rules(events)
