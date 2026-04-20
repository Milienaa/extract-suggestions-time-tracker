"""
Порівнює результати двох бенчмарків:
  - timetraker_results/          (system_prompt.md)
  - timetracker_description_results/ (system_prompt_description.md)

Генерує prompt_comparison.md
"""

import json
import pathlib
import statistics
from datetime import datetime

BASELINE_DIR = pathlib.Path("timetraker_results")
DESCRIPTION_DIR = pathlib.Path("timetracker_description_results")
OUTPUT_FILE = pathlib.Path("prompt_comparison.md")

SEGMENTS = {
    "small":  "small_dataset_results.json",
    "middle": "middle_dataset_results.json",
    "large":  "Large_dataset_results.json",
}

SEGMENT_LABELS = {"small": "Small", "middle": "Middle", "large": "Large"}


def load_results(directory: pathlib.Path, filename: str) -> list[dict]:
    path = directory / filename
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def compute_stats(results: list[dict]) -> dict | None:
    ok = [r for r in results if r.get("status") == "ok"]
    if not ok:
        return None

    total_times = sorted(r["total_time_s"] for r in ok)
    ttfts = [r["ttft_s"] for r in ok if r.get("ttft_s") is not None]
    output_tokens = [r["output_tokens"] for r in ok if r.get("output_tokens") is not None]
    n = len(total_times)

    return {
        "count": len(ok),
        "total": len(results),
        "errors": len(results) - len(ok),
        "median": round(statistics.median(total_times), 3),
        "p75": round(total_times[int(n * 0.75)], 3),
        "p90": round(total_times[int(n * 0.90)], 3),
        "p95": round(total_times[int(n * 0.95)], 3),
        "ttft_median": round(statistics.median(ttfts), 3) if ttfts else None,
        "avg_output_tokens": round(statistics.mean(output_tokens), 1) if output_tokens else None,
    }


def delta(a, b) -> str:
    """Форматує різницю b - a з знаком і відсотком."""
    if a is None or b is None:
        return "—"
    diff = b - a
    pct = (diff / a * 100) if a != 0 else 0
    sign = "+" if diff >= 0 else ""
    return f"{sign}{diff:.3f}s ({sign}{pct:.1f}%)"


def delta_tokens(a, b) -> str:
    if a is None or b is None:
        return "—"
    diff = b - a
    pct = (diff / a * 100) if a != 0 else 0
    sign = "+" if diff >= 0 else ""
    return f"{sign}{diff:.1f} ({sign}{pct:.1f}%)"


def generate_report(all_baseline: dict, all_desc: dict) -> str:
    date_str = datetime.now().strftime("%Y-%m-%d")
    lines = [
        "# Prompt Comparison Report",
        "",
        f"**Date:** {date_str}  ",
        "**Model:** gemini-2.5-flash-lite  ",
        "**Prompt A:** `system_prompt.md` (baseline — bullet list output)  ",
        "**Prompt B:** `system_prompt_description.md` (JSON output)  ",
        "",
        "> Δ = B − A. Positive Δ means B is slower / uses more tokens.",
        "",
        "---",
        "",
    ]

    # ── Overall ───────────────────────────────────────────────────────────────
    all_base_ok = [r for rs in all_baseline.values() for r in rs if r.get("status") == "ok"]
    all_desc_ok = [r for rs in all_desc.values() for r in rs if r.get("status") == "ok"]

    base_all = compute_stats(all_base_ok + [{"status": "ok", "total_time_s": r["total_time_s"],
                                              "ttft_s": r.get("ttft_s"), "output_tokens": r.get("output_tokens")}
                                             for r in all_base_ok]) if all_base_ok else None
    desc_all = compute_stats(all_desc_ok) if all_desc_ok else None

    # Simpler: compute directly
    def overall_stats(ok_results):
        if not ok_results:
            return None
        times = sorted(r["total_time_s"] for r in ok_results)
        ttfts = [r["ttft_s"] for r in ok_results if r.get("ttft_s") is not None]
        tokens = [r["output_tokens"] for r in ok_results if r.get("output_tokens") is not None]
        n = len(times)
        return {
            "count": n,
            "median": round(statistics.median(times), 3),
            "p75": round(times[int(n * 0.75)], 3),
            "p90": round(times[int(n * 0.90)], 3),
            "p95": round(times[int(n * 0.95)], 3),
            "ttft_median": round(statistics.median(ttfts), 3) if ttfts else None,
            "avg_output_tokens": round(statistics.mean(tokens), 1) if tokens else None,
        }

    base_overall = overall_stats(all_base_ok)
    desc_overall = overall_stats(all_desc_ok)

    lines += [
        "## Overall",
        "",
        f"| Metric | Prompt A (baseline) | Prompt B (description) | Δ |",
        "|---|---|---|---|",
    ]

    if base_overall and desc_overall:
        lines += [
            f"| Cases (ok) | {base_overall['count']} | {desc_overall['count']} | — |",
            f"| TTFT median | {base_overall['ttft_median']}s | {desc_overall['ttft_median']}s | {delta(base_overall['ttft_median'], desc_overall['ttft_median'])} |",
            f"| total_time median | {base_overall['median']}s | {desc_overall['median']}s | {delta(base_overall['median'], desc_overall['median'])} |",
            f"| total_time p75 | {base_overall['p75']}s | {desc_overall['p75']}s | {delta(base_overall['p75'], desc_overall['p75'])} |",
            f"| total_time p90 | {base_overall['p90']}s | {desc_overall['p90']}s | {delta(base_overall['p90'], desc_overall['p90'])} |",
            f"| total_time p95 | {base_overall['p95']}s | {desc_overall['p95']}s | {delta(base_overall['p95'], desc_overall['p95'])} |",
            f"| avg output tokens | {base_overall['avg_output_tokens']} | {desc_overall['avg_output_tokens']} | {delta_tokens(base_overall['avg_output_tokens'], desc_overall['avg_output_tokens'])} |",
        ]
    else:
        lines.append("_Недостатньо даних для порівняння overall._")

    lines += ["", "---", ""]

    # ── Per segment ───────────────────────────────────────────────────────────
    lines += ["## By Segment", ""]

    for seg_key, label in SEGMENT_LABELS.items():
        base_rs = all_baseline.get(seg_key, [])
        desc_rs = all_desc.get(seg_key, [])
        bs = compute_stats(base_rs)
        ds = compute_stats(desc_rs)

        lines += [f"### {label}", ""]

        if not bs and not ds:
            lines += ["_Немає даних для цього сегменту._", ""]
            continue

        lines += [
            f"| Metric | Prompt A | Prompt B | Δ |",
            "|---|---|---|---|",
        ]

        def fmt(v, suffix="s"):
            return f"{v}{suffix}" if v is not None else "—"

        if bs and ds:
            lines += [
                f"| Cases (ok/total) | {bs['count']}/{bs['total']} | {ds['count']}/{ds['total']} | — |",
                f"| TTFT median | {fmt(bs['ttft_median'])} | {fmt(ds['ttft_median'])} | {delta(bs['ttft_median'], ds['ttft_median'])} |",
                f"| total_time median | {fmt(bs['median'])} | {fmt(ds['median'])} | {delta(bs['median'], ds['median'])} |",
                f"| total_time p75 | {fmt(bs['p75'])} | {fmt(ds['p75'])} | {delta(bs['p75'], ds['p75'])} |",
                f"| total_time p90 | {fmt(bs['p90'])} | {fmt(ds['p90'])} | {delta(bs['p90'], ds['p90'])} |",
                f"| total_time p95 | {fmt(bs['p95'])} | {fmt(ds['p95'])} | {delta(bs['p95'], ds['p95'])} |",
                f"| avg output tokens | {fmt(bs['avg_output_tokens'], '')} | {fmt(ds['avg_output_tokens'], '')} | {delta_tokens(bs['avg_output_tokens'], ds['avg_output_tokens'])} |",
            ]
        elif bs:
            lines.append("_Prompt B: немає даних._")
        else:
            lines.append("_Prompt A: немає даних._")

        lines.append("")

    lines += ["---", "", "## Висновок", "", "_Заповніть після аналізу результатів._", ""]

    return "\n".join(lines)


def main():
    all_baseline: dict[str, list] = {}
    all_desc: dict[str, list] = {}

    for seg_key, filename in SEGMENTS.items():
        all_baseline[seg_key] = load_results(BASELINE_DIR, filename)
        all_desc[seg_key] = load_results(DESCRIPTION_DIR, filename)

    has_baseline = any(all_baseline.values())
    has_desc = any(all_desc.values())

    if not has_baseline and not has_desc:
        print("[!] Не знайдено жодних результатів. Запустіть benchmark_sprint.py та benchmark_description.py.")
        return

    if not has_baseline:
        print("[~] Попередження: результати baseline (timetraker_results/) не знайдено.")
    if not has_desc:
        print("[~] Попередження: результати description (timetracker_description_results/) не знайдено.")

    report = generate_report(all_baseline, all_desc)
    OUTPUT_FILE.write_text(report, encoding="utf-8")
    print(f"[✓] Порівняльний звіт збережено → {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    main()