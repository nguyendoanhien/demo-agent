from dataclasses import dataclass

PRICE_UNIT_TOKENS = 1_000_000


@dataclass(frozen=True)
class UsageRecord:
    model: str
    elapsed_ms: float
    input_tokens: int
    cache_creation_input_tokens: int
    cache_read_input_tokens: int
    output_tokens: int
    request_id: str | None = None

    @classmethod
    def from_response(
        cls, response: object, model: str, elapsed_ms: float
    ) -> "UsageRecord":
        usage = getattr(response, "usage")
        return cls(
            model=model,
            elapsed_ms=elapsed_ms,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            cache_creation_input_tokens=(
                getattr(usage, "cache_creation_input_tokens", 0) or 0
            ),
            cache_read_input_tokens=(
                getattr(usage, "cache_read_input_tokens", 0) or 0
            ),
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            request_id=getattr(response, "_request_id", None),
        )

    @property
    def total_input_tokens(self) -> int:
        return (
            self.input_tokens
            + self.cache_creation_input_tokens
            + self.cache_read_input_tokens
        )

    def cost_usd(self, pricing: dict | None) -> tuple[float | None, str]:
        if not pricing:
            return None, "pricing not configured"

        rates = pricing.get("models", {}).get(self.model)
        if not rates:
            return None, f"no configured price for model {self.model}"

        amount = (
            self.input_tokens * rates["input"]
            + self.cache_creation_input_tokens * rates["cache_write"]
            + self.cache_read_input_tokens * rates["cache_read"]
            + self.output_tokens * rates["output"]
        ) / PRICE_UNIT_TOKENS
        return amount, ""
