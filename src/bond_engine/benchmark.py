"""Reproducible benchmark suite for 1x and 10x bond pricing loads."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import json
import os
import platform
import time

from bond_engine.batch import price_batch
from bond_engine.models import BondInput
from bond_engine.pricing import price_bond


def _get_ram_gb() -> str:
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return f"{kb / (1024 * 1024):.2f} GiB"
    except OSError:
        pass
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if pages > 0 and page_size > 0:
            return f"{(pages * page_size) / (1024 ** 3):.2f} GiB"
    except (ValueError, OSError, AttributeError):
        pass
    return "unknown"


def _build_synthetic_dataset(count: int) -> list[BondInput]:
    """Build a deterministic synthetic mix of yield-priced and YTM-solved bonds."""
    bonds: list[BondInput] = []
    dcs = ("30/360_BOND_BASIS", "ACT/365F", "ACT/360", "ACT/ACT_ICMA")
    freqs = (1, 2, 4)
    for i in range(count):
        freq = freqs[i % len(freqs)]
        dc = dcs[i % len(dcs)]
        coupon = Decimal("0.04") + Decimal(i % 8) * Decimal("0.005")
        years = 2 + (i % 10)
        settle = date(2026, 1, 1) + timedelta(days=(i % 180))
        mat = date(2026 + years, 1, 1)
        if i % 5 == 0:
            bonds.append(
                BondInput(
                    face_value=Decimal("1000"),
                    coupon_rate=coupon,
                    frequency=freq,
                    issue_date=date(2026, 1, 1),
                    settlement_date=settle,
                    maturity_date=mat,
                    clean_price=Decimal("985.00") + Decimal(i % 30),
                    day_count=dc,
                )
            )
        else:
            bonds.append(
                BondInput(
                    face_value=Decimal("1000"),
                    coupon_rate=coupon,
                    frequency=freq,
                    issue_date=date(2026, 1, 1),
                    settlement_date=settle,
                    maturity_date=mat,
                    yield_rate=Decimal("0.05") + Decimal(i % 6) * Decimal("0.005"),
                    day_count=dc,
                )
            )
    return bonds


def _percentile(sorted_vals: list[float], pct: float) -> float:
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def run_benchmark(base_count: int = 500) -> dict:
    """Run 1x and 10x benchmarks and return structured metrics."""
    try:
        import QuantLib as ql
        ql_ver = ql.__version__
    except ImportError:
        ql_ver = "not-installed"

    workers = min(4, os.cpu_count() or 2)
    results: dict = {
        "environment": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
            "ram_total": _get_ram_gb(),
            "quantlib_version": ql_ver,
        },
        "dataset": (
            "Deterministic synthetic mix: 80% yield-priced + 20% clean_price YTM-solved, "
            "frequencies {1,2,4}, 2-11y maturities, all 4 day-count conventions."
        ),
        "runs": [],
    }

    for label, n in (("1x", base_count), ("10x", base_count * 10)):
        dataset = _build_synthetic_dataset(n)

        # Serial per-bond latency + throughput
        latencies_ms: list[float] = []
        t0 = time.perf_counter()
        for b in dataset:
            s0 = time.perf_counter_ns()
            price_bond(b)
            latencies_ms.append((time.perf_counter_ns() - s0) / 1_000_000.0)
        elapsed_serial = time.perf_counter() - t0
        latencies_ms.sort()

        # Parallel batch throughput
        t1 = time.perf_counter()
        price_batch(dataset, workers=workers)
        elapsed_parallel = time.perf_counter() - t1

        results["runs"].append(
            {
                "load": label,
                "bonds": n,
                "serial_elapsed_s": round(elapsed_serial, 4),
                "serial_bonds_per_sec": round(n / elapsed_serial, 2),
                "p50_ms": round(_percentile(latencies_ms, 50), 4),
                "p95_ms": round(_percentile(latencies_ms, 95), 4),
                "p99_ms": round(_percentile(latencies_ms, 99), 4),
                "parallel_workers": workers,
                "parallel_elapsed_s": round(elapsed_parallel, 4),
                "parallel_bonds_per_sec": round(n / elapsed_parallel, 2),
            }
        )

    return results


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
