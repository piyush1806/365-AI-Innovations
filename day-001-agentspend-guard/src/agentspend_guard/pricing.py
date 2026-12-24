"""Token pricing helper. Rates are caller-supplied; defaults are examples only."""
from decimal import Decimal
# USD per 1M tokens (input, output) - EXAMPLE placeholders, override via env/config.
EXAMPLE_RATES={"example-small":(Decimal("0.15"),Decimal("0.60")),
               "example-large":(Decimal("2.50"),Decimal("10.00"))}
def estimate_cost(model,input_tokens,output_tokens,rates=None):
    rates=rates or EXAMPLE_RATES
    if model not in rates: raise KeyError(f"no rate for model {model!r}; supply rates=")
    ri,ro=rates[model]
    return (Decimal(input_tokens)*ri+Decimal(output_tokens)*ro)/Decimal(1_000_000)
