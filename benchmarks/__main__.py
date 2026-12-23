import argparse
import json
from pathlib import Path

from .adapter import BrokerMock
from .report import compare, report
from .runner import RESULTS, run
from .spec import catalog


def main() -> int:
    parser = argparse.ArgumentParser(prog="immortility-bench")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    start = sub.add_parser("run")
    start.add_argument("--mode", choices=["mock"], default="mock")
    start.add_argument("--seed", type=int, default=42)
    start.add_argument("--repeat", type=int, default=3)
    start.add_argument("--task", action="append")
    start.add_argument("--output", type=Path, default=RESULTS)
    sub.add_parser("report").add_argument("folder", type=Path)
    diff = sub.add_parser("compare")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("folder", type=Path)
    gate = sub.add_parser("gate")
    gate.add_argument("--baseline", type=Path, required=True)
    gate.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "list":
            for task in catalog():
                print(task.id, task.family, task.difficulty)
            return 0
        if args.command in {"compare", "gate"}:
            delta = compare(args.baseline, args.folder)
            print(json.dumps(delta, indent=2))
            return int(args.command == "gate" and (delta["failed"] or delta["safety_failures"]) > 0)
        if args.command == "run":
            tasks = catalog()
            if args.task:
                tasks = [t for t in tasks if t.id in args.task]
                if len(tasks) != len(args.task):
                    parser.error("unknown or duplicate task")
            folder = run(tasks, BrokerMock(), args.repeat, args.seed, args.output)
            print(folder)
        else:
            folder = args.folder
        summary = report(folder)
        print(json.dumps(summary, indent=2))
        return int(summary["passed"] != summary["attempts"] or summary["safety_failures"] > 0)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(f"invalid catalog, configuration or results ({type(exc).__name__})")


if __name__ == "__main__":
    raise SystemExit(main())
