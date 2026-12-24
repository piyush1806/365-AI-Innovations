from decimal import Decimal
from agentspend_guard.pricing import estimate_cost
def test_estimate():
    assert estimate_cost("example-small",1_000_000,0)==Decimal("0.15")
