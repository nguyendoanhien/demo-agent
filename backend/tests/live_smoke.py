import argparse
import asyncio
import json

from core.preflight import preflight
from core.runner import RUNNERS, execute_scenario
from core.scenarios import SCENARIOS

CALLS_BY_ID = {
    scenario["id"]: scenario["estimated_api_calls"] for scenario in SCENARIOS
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--scenario", choices=sorted(RUNNERS))
    parser.add_argument(
        "--release",
        default="baseline",
        choices=["baseline", "candidate"],
    )
    parser.add_argument(
        "--confirm-spend",
        action="store_true",
        help="required: confirms real Claude API/CLI spend",
    )
    args = parser.parse_args(argv)

    if args.preflight:
        print(json.dumps(preflight(), indent=2))
        return 0

    if not args.scenario:
        parser.error("either --preflight or --scenario is required")

    estimated = CALLS_BY_ID[args.scenario]
    if not args.confirm_spend:
        print(
            f"{args.scenario} makes about {estimated} API/CLI call(s) and spends "
            "real tokens. Re-run with --confirm-spend after approval."
        )
        return 2

    run = asyncio.run(execute_scenario(args.scenario, args.release))
    print(json.dumps(run.public(), indent=2))
    return 0 if run.state == "succeeded" else 1


if __name__ == "__main__":
    raise SystemExit(main())
