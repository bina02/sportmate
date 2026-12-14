"""Summarize the load-test results as Markdown tables and one chart.

    python -m loadtest.report                    # tables to stdout
    python -m loadtest.report --chart ../docs/img/capacity-strategies.png

Reads what `loadtest/run.sh` and `loadtest/guard_bench.py` left in loadtest/results.
"""

import argparse
import csv
import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
STRATEGIES = ["naive", "pessimistic_lock", "conditional_update", "redis_counter"]


def locust_row(prefix: Path, name: str = "Aggregated") -> dict | None:
    stats = Path(f"{prefix}_stats.csv")
    if not stats.exists():
        return None
    with stats.open() as file:
        return next(row for row in csv.DictReader(file) if row["Name"] == name)


def end_to_end(scenario: str, users: int) -> list[dict]:
    rows = []
    for strategy in STRATEGIES:
        prefix = RESULTS / f"{scenario}-{strategy}-{users}"
        stats = locust_row(prefix)
        if stats is None:
            continue
        check = json.loads(Path(f"{prefix}.verify.json").read_text())
        requests, failures = int(stats["Request Count"]), int(stats["Failure Count"])
        rows.append(
            {
                "strategy": strategy,
                "requests": requests,
                "per_second": float(stats["Requests/s"]),
                "p50": int(stats["50%"]),
                "p95": int(stats["95%"]),
                "p99": int(stats["99%"]),
                "errors": 100 * failures / requests,
                "overbooked": check["overbooked_seats"],
                "stranded": check["stranded_games"],
            }
        )
    return rows


def print_tables() -> None:
    for scenario, users in (("rush", 500), ("rush", 1000), ("churn", 500)):
        rows = end_to_end(scenario, users)
        if not rows:
            continue
        print(f"\n{scenario}, {users} players\n")
        print("| Strategy | Requests | Requests/s | p50 | p95 | p99 | Errors | Overbooked seats |")
        print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for r in rows:
            print(
                f"| `{r['strategy']}` | {r['requests']:,} | {r['per_second']:.0f} "
                f"| {r['p50'] / 1000:.1f} s | {r['p95'] / 1000:.1f} s | {r['p99'] / 1000:.1f} s "
                f"| {r['errors']:.2f}% | {r['overbooked']} |"
            )
    bench = RESULTS / "guard_bench.json"
    if bench.exists():
        print("\nseat step only\n")
        print("| Strategy | Reservations/s | p50 | p95 | p99 | Seats granted (21 free) |")
        print("| --- | ---: | ---: | ---: | ---: | ---: |")
        for r in json.loads(bench.read_text()):
            print(
                f"| `{r['strategy']}` | {r['per_second']:,} | {r['p50_ms']} ms | {r['p95_ms']} ms "
                f"| {r['p99_ms']} ms | {r['seats_granted']} |"
            )


def draw_chart(path: Path, users: int) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rush = {r["strategy"]: r for r in end_to_end("rush", users)}
    bench = {r["strategy"]: r for r in json.loads((RESULTS / "guard_bench.json").read_text())}
    panels = [
        (
            f"Overbooked seats\n{users:,} players, 10 games of 22",
            {s: rush[s]["overbooked"] for s in STRATEGIES},
            "{:,.0f}",
        ),
        (
            f"Join request, 95th percentile (s)\n{users:,} players at once",
            {s: rush[s]["p95"] / 1000 for s in STRATEGIES},
            "{:.1f}",
        ),
        (
            "Seat step alone (reservations/s)\n50 connections, one game",
            {s: bench[s]["per_second"] for s in STRATEGIES},
            "{:,.0f}",
        ),
    ]
    ink, muted, blue = "#191919", "#666666", "#257de0"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    figure, axes = plt.subplots(1, 3, figsize=(12, 2.9), sharey=True)
    order = STRATEGIES[::-1]
    for axis, (title, values, label) in zip(axes, panels, strict=True):
        bars = axis.barh(order, [values[s] for s in order], height=0.55, color=blue)
        axis.bar_label(bars, labels=[label.format(values[s]) for s in order], padding=4, color=ink)
        axis.set_title(title, loc="left", fontsize=10, color=ink)
        axis.set_xlim(0, max(values.values()) * 1.2 or 1)
        axis.xaxis.set_visible(False)
        axis.tick_params(axis="y", length=0, labelcolor=muted)
        for side in ("top", "right", "bottom"):
            axis.spines[side].set_visible(False)
        axis.spines["left"].set_color("#cccccc")
    figure.tight_layout(w_pad=3)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=160, facecolor="white")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chart", type=Path, help="write the comparison chart to this PNG")
    parser.add_argument("--users", type=int, default=1000, help="rush size shown in the chart")
    args = parser.parse_args()
    print_tables()
    if args.chart:
        draw_chart(args.chart, args.users)


if __name__ == "__main__":
    main()
