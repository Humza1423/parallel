"""Only uses built-in fictional texts. Reports every mode for each conversation."""

import argparse
import json
import time

import simulation
from benchmark import evaluate
from examples import examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--without-cadence",
        action="store_true",
        help="Disable the learned burst-length bias in this benchmark process",
    )
    options = parser.parse_args()
    if options.without_cadence:
        simulation.cadence = lambda tokenizer, dialogue: []
    for thread in examples():
        started = time.monotonic()
        result = evaluate(thread["messages"], "partner", limit=1, repeats=5)
        print(
            json.dumps(
                dict(
                    example=thread["name"],
                    seconds=round(time.monotonic() - started, 2),
                    **result.report(),
                ),
                allow_nan=False,
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
