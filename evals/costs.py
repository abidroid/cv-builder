"""What model calls cost, and the guard that stops a run before it gets expensive."""

from evals.schemas import Usage

# US dollars per million tokens: input, output, cache read, cache write.
# Official price lists of Anthropic and OpenAI, read on 27 December 2026. Haiku's
# price is for prompts up to 100,000 tokens; ours are far below that.
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "gpt-6.1-terra": (1.00, 5.00, 0.05, 1.25),
    "gpt-6.2-sol": (2.00, 10.00, 0.10, 2.50),
}


def cost_of(usage: list[Usage], cached: bool = True) -> float:
    """Add up the price of some calls.

    Args:
        usage: The calls.
        cached: False shows the price as if nothing had been cached.

    Returns:
        US dollars.

    Raises:
        KeyError: If a model has no price; guessing one would falsify the report.
    """
    total = 0.0
    for call in usage:
        price_in, price_out, price_read, price_write = PRICES[call.model]
        read, write = (call.cache_read, call.cache_write) if cached else (0, 0)
        fresh = call.tokens_in - read - write
        total += fresh * price_in + read * price_read + write * price_write
        total += call.tokens_out * price_out
    return total / 1_000_000


class Budget:
    """Counts what a run has spent, test equipment included."""

    def __init__(self, limit: float) -> None:
        """Set the limit in US dollars."""
        self.limit = limit
        self.spent = 0.0

    def add(self, *usage: Usage) -> None:
        """Record calls that were just paid for."""
        self.spent += cost_of(list(usage))

    @property
    def is_used_up(self) -> bool:
        """Whether no new case may start; cases already running are finished."""
        return self.spent >= self.limit
