"""Experiment 1: does the same public input always give the same map?"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
from typing import Any

from ..astro.catalogue import Catalogue
from ..astro.mapping import MappingConfig, Selection, build_map
from ..service import Cosmomine


def reference_configs(catalogue: Catalogue, cfg: dict[str, Any]) -> list[MappingConfig]:
    r = cfg["reproducibility"]
    return [
        MappingConfig.for_catalogue(catalogue, epoch, selection=Selection(count=count), quantum_exponent=cfg["quantum_exponent"]) for epoch in r["epochs"] for count in r["counts"]
    ]


def fingerprints(app: Cosmomine, cfg: dict[str, Any]) -> list[str]:
    catalogue = app.catalogue(cfg["catalogue"])
    return [build_map(catalogue, c).fingerprint for c in reference_configs(catalogue, cfg)]


def run(app: Cosmomine, cfg: dict[str, Any], other_pythons: list[str] | None = None) -> dict[str, Any]:
    catalogue = app.catalogue(cfg["catalogue"])
    configs = reference_configs(catalogue, cfg)
    reference = [build_map(catalogue, c).fingerprint for c in configs]
    rows = []

    same = all(fingerprints(app, cfg) == reference for _ in range(cfg["reproducibility"]["in_process_runs"]))
    rows.append({"condition": f"{cfg['reproducibility']['in_process_runs']} repeats in one process", "identical": same})

    stars = list(catalogue.stars)
    random.Random(cfg["seed"]).shuffle(stars)
    shuffled = Catalogue(catalogue.id, catalogue.name, catalogue.release, catalogue.kind, catalogue.reference_epoch,
                         tuple(stars), catalogue.provenance)  # fmt: skip
    rows.append({"condition": "catalogue rows in random order",
                 "identical": [build_map(shuffled, c).fingerprint for c in configs] == reference})  # fmt: skip

    settings = [{"TZ": "UTC", "PYTHONHASHSEED": "1"}, {"TZ": "Asia/Kolkata", "PYTHONHASHSEED": "2", "LC_ALL": "de_DE.UTF-8"},
                {"TZ": "America/New_York", "PYTHONHASHSEED": "3", "LC_ALL": "C"}]  # fmt: skip
    for i in range(cfg["reproducibility"]["subprocess_runs"]):
        extra = settings[i % len(settings)]
        rows.append({"condition": "separate process, " + ", ".join(f"{k}={v}" for k, v in extra.items()),
                     **_external(sys.executable, extra, reference)})  # fmt: skip
    for python in other_pythons or []:
        rows.append({"condition": "separate installation", **_external(python, {"PYTHONPATH": ""}, reference)})
    return {
        "maps": [{"epoch": c.epoch, "count": c.selection.count, "fingerprint": f} for c, f in zip(configs, reference)],
        "conditions": rows,
        "all_identical": all(r["identical"] for r in rows),
        "separate_installations_tested": len(other_pythons or []),
    }


def _external(python: str, extra: dict[str, str], reference: list[str]) -> dict[str, Any]:
    code = ("import json,platform;from cosmomine.cli import fingerprint_report;"
            "print(json.dumps({'f':fingerprint_report(),'p':platform.python_version(),'s':platform.platform()}))")  # fmt: skip
    done = subprocess.run([python, "-c", code], env={**os.environ, **extra}, capture_output=True, text=True, timeout=300)
    if done.returncode:
        return {"identical": False, "error": done.stderr.strip().splitlines()[-1:] or ["failed"]}
    out = json.loads(done.stdout)
    return {"identical": out["f"] == reference, "python": out["p"], "platform": out["s"]}
