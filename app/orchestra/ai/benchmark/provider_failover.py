"""Execute canonical extraction fallback with controlled provider failures."""
import asyncio
import json
from time import perf_counter

from app.orchestra.ai.benchmark._support import (
    ControlledClient, configure_output, controlled_providers, report,
)
from app.orchestra.ai.knowledge.extraction.common import complete_extraction


async def run():
    rows = []
    for scenario, outcome in (
        ("provider_timeout", TimeoutError("Controlled upstream timeout")),
        ("malformed_json", "invalid JSON"),
        ("truncated_response", ('{"facts": []}', "length")),
    ):
        primary = ControlledClient([outcome])
        secondary = ControlledClient(['{"facts": [], "entities": []}'])
        providers = [("primary", primary, "controlled"), ("secondary", secondary, "controlled")]
        started = perf_counter()
        with controlled_providers(providers):
            result, ordered = await complete_extraction(
                providers, [], max_tokens=128, timeout=1,
                require_complete=True, parse=json.loads,
            )
        rows.append(dict(
            scenario=scenario, selected_provider=ordered[0][0],
            primary_calls=primary.calls, secondary_calls=secondary.calls,
            elapsed_ms=round((perf_counter() - started) * 1000, 3),
            passed=(ordered[0][0] == "secondary" and primary.calls == 1
                    and secondary.calls == 1 and result == {"facts": [], "entities": []}),
        ))

    failed = ControlledClient([TimeoutError("Controlled upstream timeout")])
    providers = [("only", failed, "controlled")]
    raised = False
    with controlled_providers(providers):
        try:
            await complete_extraction(providers, [], max_tokens=128, timeout=1, parse=json.loads)
        except RuntimeError:
            raised = True
    rows.append(dict(scenario="all_providers_fail", calls=failed.calls,
                     passed=raised and failed.calls == 1))
    return report("provider_failover", rows)


if __name__ == "__main__":
    configure_output()
    raise SystemExit(asyncio.run(run()))
