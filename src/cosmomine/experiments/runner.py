"""Run experiments, keep their history, and turn results into Markdown."""

from __future__ import annotations

import json
import os
import platform
import re
import time
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from .. import __version__
from ..errors import ValidationError
from ..service import Cosmomine, bundled_data
from . import entropy, performance, reproducibility, security, sensitivity

EXPERIMENTS = {
    "reproducibility": ("Experiment 1: reproducibility", reproducibility.run),
    "sensitivity": ("Experiment 2: sensitivity", sensitivity.run),
    "entropy": ("Experiment 3: entropy assessment", entropy.run),
    "performance": ("Experiment 4: performance", performance.run),
    "security": ("Experiment 5: security tests", security.run),
}
_RUN_ID = re.compile(r"(ref|\d{8}T\d{6}Z)-[a-z]+")


def load_config(path: Path | None = None) -> dict[str, Any]:
    source = path or Path(__file__).with_name("config.json")
    data: dict[str, Any] = json.loads(source.read_text("utf-8"))
    return data


def _cpu() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def environment() -> dict[str, Any]:
    from cryptography.hazmat.backends.openssl import backend

    return {
        "cosmomine": __version__, "python": platform.python_version(), "platform": platform.platform(), "cpu": _cpu(),
        "logical_cpus": os.cpu_count(), "openssl": backend.openssl_version_text(),
        **{n: metadata.version(n) for n in ("cryptography", "numpy", "scipy")},
    }  # fmt: skip


def run(app: Cosmomine, name: str, config: dict[str, Any] | None = None, out: Path | None = None, **options: Any) -> dict[str, Any]:
    if name not in EXPERIMENTS:
        raise ValidationError(f"unknown experiment; choose from {', '.join(EXPERIMENTS)}")
    cfg = config or load_config()
    title, work = EXPERIMENTS[name]
    started = datetime.now(UTC)
    clock = time.perf_counter()
    results = work(app, cfg, **options)
    record = {
        "id": f"{started:%Y%m%dT%H%M%SZ}-{name}", "experiment": name, "title": title, "started_utc": f"{started:%Y-%m-%dT%H:%M:%SZ}",
        "seconds": round(time.perf_counter() - clock, 2), "environment": environment(), "config": cfg, "results": results,
    }  # fmt: skip
    folder = out or app.home / "experiments"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{record['id']}.json"
    partial = target.with_suffix(".partial")
    partial.write_text(json.dumps(record, indent=1) + "\n", "utf-8", newline="\n")
    partial.replace(target)
    return record


def _folders(app: Cosmomine) -> list[tuple[Path, bool]]:
    return [(app.home / "experiments", False), (bundled_data() / "reference_results", True)]


def history(app: Cosmomine) -> list[dict[str, Any]]:
    rows = []
    for folder, shipped in _folders(app):
        for path in sorted(folder.glob("*.json"), reverse=True):
            try:
                r = json.loads(path.read_text("utf-8"))
                rows.append({"id": path.stem, "experiment": r["experiment"], "title": r["title"], "started_utc": r["started_utc"],
                             "seconds": r["seconds"], "shipped_reference": shipped, "platform": r["environment"]["platform"]})  # fmt: skip
            except (OSError, ValueError, KeyError):
                continue
    return rows


def load(app: Cosmomine, run_id: str) -> dict[str, Any]:
    if not _RUN_ID.fullmatch(run_id):
        raise ValidationError("not a valid experiment id")
    for folder, _ in _folders(app):
        path = folder / f"{run_id}.json"
        if path.is_file():
            data: dict[str, Any] = json.loads(path.read_text("utf-8"))
            return data
    raise ValidationError("no such experiment run")


# Markdown -----------------------------------------------------------------------------------


def _table(head: list[str], rows: list[list[Any]]) -> str:
    def cell(v: Any) -> str:
        if v is None:
            return "n/a"
        if isinstance(v, bool):
            return "yes" if v else "no"
        if isinstance(v, float):
            return f"{v:,.0f}" if abs(v) >= 999.5 else f"{v:.3g}"
        return f"{v:,}" if isinstance(v, int) else str(v).replace("|", "\\|")

    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(cell(v) for v in r) + " |" for r in rows]) + "\n"


def _bytes(n: int) -> str:
    for unit, size in (("MiB", 1048576), ("KiB", 1024)):
        if n >= size:
            return f"{n / size:.3g} {unit}"
    return f"{n} B"


def markdown(record: dict[str, Any]) -> str:
    r, name, env = record["results"], record["experiment"], record["environment"]
    parts = [f"## {record['title']}\n", f"Run {record['id']}, {record['seconds']} s, on {env['platform']}, Python {env['python']}, {env['cpu']}.\n"]
    if name == "reproducibility":
        parts += [_table(["Condition", "Identical maps", "Python", "Platform"],
                         [[c["condition"], c["identical"], c.get("python", "same"), c.get("platform", "same")] for c in r["conditions"]]),
                  _table(["Epoch", "Stars", "Fingerprint"], [[m["epoch"], m["count"], f"`{m['fingerprint']}`"] for m in r["maps"]])]  # fmt: skip
    elif name == "sensitivity":
        parts += [_table(["Group", "Change", "Catalogue digest changed", "Geometry changed", "Fingerprint changed", "Stars in a new cell", "Largest shift (mas)", "As expected"],
                         [[c["group"], c["change"], c["catalogue_digest_changed"], c["geometry_changed"], c["fingerprint_changed"], c["stars_in_new_cell"], c["largest_shift_mas"], c["as_expected"]] for c in r["cases"]]),
                  f"Mean fingerprint bits changed when it changes: {r['mean_fingerprint_bits_changed']:.1f} of 256. This is a property of SHA-256, not of astronomy.\n",
                  "Implementation error: 64-bit floats used in place of exact decimals\n",
                  _table(["Grid exponent", "Stars", "Stars in a different cell"], [[f["quantum_exponent"], f["stars"], f["stars_in_different_cell"]] for f in r["implementation_errors"]["float64_instead_of_decimal"]]),
                  r["implementation_errors"]["how_told_apart"] + "\n"]  # fmt: skip
    elif name == "entropy":
        parts += [_table(["Source", "Kind", "Credited min-entropy", "Rebuilt exactly from public files", "SP 800-22 tests consistent", "SP 800-90B minimum per bit"],
                         [[s["title"], s["kind"], s["credited_min_entropy"], s["recomputed_from_public_files"], f"{s['sp800_22']['consistent']} of {s['sp800_22']['applicable']}", s["sp800_90b_per_bit"]["minimum"]] for s in r["sources"]]),
                  r["finding"] + "\n", "Noise in real TESS measurements\n",
                  _table(["Light curve", "Samples", "Measured noise / stated error", "Marginal min-entropy per sample", "Gaussian theory"],
                         [[t["id"], t["samples"], t["noise_over_error"], t["marginal_min_entropy_per_sample"], t["gaussian_theory_per_sample"]] for t in r["tess_noise"]]),
                  "Would a second survey agree? (simulation from published covariances)\n",
                  _table(["At", "Grid exponent", "Cell (mas)", "Stars in the same cell", "log10 chance that the whole map agrees", "Uncertainty bits per star"],
                         [[m["at"], m["quantum_exponent"], m["cell_mas"], m["stars_in_same_cell"], m["log10_chance_whole_map_agrees"] if m["log10_chance_whole_map_agrees"] is not None else "too small to measure", m["uncertainty_bits_per_star"]] for m in r["remeasurement"]["rows"]]),
                  "Limits\n", "".join(f"- {x}\n" for x in r["limits"])]  # fmt: skip
    elif name == "performance":
        k = r["key_derivation"]
        parts += [_table(["Operation", "Median ms"], [["HKDF-SHA-256", k["hkdf_sha256"]["median_ms"]], ["Argon2id (passphrase only)", k["argon2id_64MiB_3_passes"]["median_ms"]],
                                                      *[[f"Map of {m['stars']} stars", m["median_ms"]] for m in r["mapping"]]]),
                  _table(["Cipher", "Message", "Encrypt ms", "Encrypt, map ready ms", "Baseline encrypt ms", "Decrypt ms", "Baseline decrypt ms", "Overhead", "Baseline overhead", "Peak memory", "Baseline peak"],
                         [[m["suite"], _bytes(m["message_bytes"]), m["encrypt"]["median_ms"], m["encrypt_map_ready"]["median_ms"], m["baseline_encrypt"]["median_ms"], m["decrypt"]["median_ms"], m["baseline_decrypt"]["median_ms"], f"{m['overhead_bytes']} B", f"{m['baseline_overhead_bytes']} B", _bytes(m["peak_bytes_encrypt"]), _bytes(m["baseline_peak_bytes_encrypt"])] for m in r["messages"]]),
                  "".join(f"- {x}\n" for x in r["notes"])]  # fmt: skip
    else:
        parts += [f"{r['passed']} of {r['total']} checks passed.\n",
                  _table(["Group", "Check", "Passed", "Detail"], [[c["group"], c["check"], c["passed"], c["detail"]] for c in r["checks"]])]  # fmt: skip
    return "\n".join(parts)
