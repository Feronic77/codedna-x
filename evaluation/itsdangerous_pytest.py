"""Run the pinned upstream suite against both downstream trees."""

import argparse
from functools import partial

from codedna.pytest_runner import run_upstream
from evaluation.investigate_itsdangerous import main

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ignore-utcfromtimestamp-warning", action="store_true")
    args = parser.parse_args()
    main(
        downstream_runner=partial(
            run_upstream, diagnostic=args.ignore_utcfromtimestamp_warning
        )
    )
