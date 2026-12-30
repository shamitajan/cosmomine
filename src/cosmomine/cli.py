"""Command line. Secrets are read from a protected file, standard input or a prompt, never from arguments."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import __version__
from .astro.epoch import julian_year_from_utc
from .astro.mapping import ORDERINGS, RANKINGS, MappingConfig, Selection
from .crypto.envelope import SUITES
from .crypto.keys import SecretKey, generate_key, protect_key, unprotect_key
from .crypto.representation import REPRESENTATIONS
from .errors import CosmomineError, ValidationError
from .service import REPLAY_POLICIES, Cosmomine


def fingerprint_report() -> list[str]:
    """Fingerprints of the reference maps, for comparing installations."""
    import tempfile

    from .experiments.reproducibility import fingerprints
    from .experiments.runner import load_config

    with tempfile.TemporaryDirectory() as folder:
        return fingerprints(Cosmomine(Path(folder)), load_config())


def _passphrase(prompt: str, confirm: bool = False) -> str:
    if (value := os.environ.get("COSMOMINE_PASSPHRASE")) is not None:
        return value
    value = getpass.getpass(prompt)
    if confirm and getpass.getpass("Repeat it: ") != value:
        raise ValidationError("the two passphrases differ")
    return value


def _secret(args: argparse.Namespace, confirm: bool) -> SecretKey | str:
    if args.key_file:
        return unprotect_key(Path(args.key_file).read_bytes(), _passphrase("Passphrase of the key file: "))
    if args.key_stdin:
        return SecretKey.from_text(sys.stdin.readline())
    return _passphrase("Message passphrase: ", confirm)


def _write(path: str, data: bytes, force: bool) -> None:
    with open(path, "wb" if force else "xb") as f:
        f.write(data)


def _config(app: Cosmomine, args: argparse.Namespace) -> MappingConfig:
    epoch = args.epoch
    if epoch == "now":
        epoch = julian_year_from_utc(datetime.now(UTC))
    return MappingConfig.for_catalogue(
        app.catalogue(args.catalogue), epoch, ordering=args.ordering, quantum_exponent=args.grid,
        selection=Selection(count=args.stars, rank_by=args.rank_by, mag_max=args.mag_max, ruwe_max=args.ruwe_max),
    )  # fmt: skip


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cosmomine", description="Experimental celestial-context encryption research prototype.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--home", type=Path, help="folder for local data (default: per-user application data)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("serve", help="start the local web interface")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")

    s = sub.add_parser("keygen", help="make a secret key and save it in a passphrase-protected file")
    s.add_argument("--out", required=True)
    s.add_argument("--force", action="store_true")

    sub.add_parser("catalogues", help="list installed catalogues")
    s = sub.add_parser("import-catalogue", help="import a CSV with Gaia archive column names and units")
    s.add_argument("file")
    for name in ("id", "name", "release", "epoch"):
        s.add_argument(f"--{name}", required=True)
    s.add_argument("--source-url", default="")
    s.add_argument("--licence", default="")

    def mapping_options(s: argparse.ArgumentParser) -> None:
        s.add_argument("--catalogue", default="gaia-dr3-sample-1000")
        s.add_argument("--epoch", default="2026.5", help="Julian year, or 'now'")
        s.add_argument("--stars", type=int, default=64)
        s.add_argument("--rank-by", choices=RANKINGS, default="magnitude")
        s.add_argument("--ordering", choices=ORDERINGS, default="declination")
        s.add_argument("--grid", type=int, default=10, help="grid exponent k; the step is 10^-k")
        s.add_argument("--mag-max")
        s.add_argument("--ruwe-max")

    def secret_options(s: argparse.ArgumentParser) -> None:
        g = s.add_mutually_exclusive_group(required=True)
        g.add_argument("--key-file", help="file made by keygen")
        g.add_argument("--key-stdin", action="store_true", help="read the key text from standard input")
        g.add_argument("--passphrase", action="store_true", help="use a passphrase instead of a key")

    s = sub.add_parser("map", help="build a celestial map and print its public fingerprint")
    mapping_options(s)
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("encrypt", help="encrypt a file")
    s.add_argument("file")
    s.add_argument("--out", required=True)
    s.add_argument("--force", action="store_true")
    s.add_argument("--suite", choices=list(SUITES), default="AES-256-GCM")
    s.add_argument("--representation", choices=REPRESENTATIONS, default="none")
    mapping_options(s)
    secret_options(s)
    s = sub.add_parser("inspect", help="show the public metadata of an encrypted file")
    s.add_argument("file")
    s = sub.add_parser("decrypt", help="decrypt and authenticate a file")
    s.add_argument("file")
    s.add_argument("--out", required=True)
    s.add_argument("--force", action="store_true")
    s.add_argument("--replay", choices=REPLAY_POLICIES, default="reject")
    secret_options(s)

    s = sub.add_parser("experiment", help="run one experiment, or all")
    s.add_argument("name", choices=["all", "reproducibility", "sensitivity", "entropy", "performance", "security"])
    s.add_argument("--config", type=Path)
    s.add_argument("--out", type=Path, help="folder for the JSON results")
    s.add_argument("--report", type=Path, help="also write a Markdown report")
    s.add_argument("--other-python", action="append", default=[], help="Python of a second installation to compare (repeatable)")
    sub.add_parser("fingerprints", help="print the reference map fingerprints as JSON")
    return p


def _run(args: argparse.Namespace) -> int:
    if args.command == "fingerprints":
        print(json.dumps(fingerprint_report()))
        return 0
    app = Cosmomine(args.home)
    if args.command == "serve":
        from .web.server import serve

        serve(app, args.port, open_browser=not args.no_browser)
    elif args.command == "keygen":
        key = generate_key()
        _write(args.out, protect_key(key, _passphrase("Passphrase to protect the key file: ", confirm=True)), args.force)
        print(f"Saved protected key {key.key_id} to {args.out}")
    elif args.command == "catalogues":
        found, problems = app.catalogues()
        for c in found:
            print(f"{c.id}  [{c.kind}]  {c.release}, {len(c.stars)} stars, J{c.reference_epoch}, sha256 {c.sha256}")
        for problem in problems:
            print("REFUSED", problem, file=sys.stderr)
    elif args.command == "import-catalogue":
        c = app.import_catalogue(Path(args.file).read_bytes(), id=args.id, name=args.name, release=args.release, reference_epoch=args.epoch,
                                 provenance={"origin_url": args.source_url, "licence": args.licence,
                                             "accessed": f"{datetime.now(UTC):%Y-%m-%d}"})  # fmt: skip
        print(f"Imported {c.id}: {len(c.stars)} stars, sha256 {c.sha256}")
    elif args.command == "map":
        m = app.map(_config(app, args))
        if args.json:
            print(json.dumps({"config": m.config.to_dict(), "fingerprint": m.fingerprint, "geometry_sha256": m.geometry_sha256}, indent=2))
        else:
            print(f"{len(m.stars)} stars at J{m.config.epoch}\nfingerprint {m.fingerprint}")
    elif args.command == "encrypt":
        content = Path(args.file).read_bytes()
        sealed = app.encrypt(content, _secret(args, True), _config(app, args), filename=Path(args.file).name,
                             media_type="application/octet-stream", suite=args.suite, representation=args.representation)  # fmt: skip
        _write(args.out, sealed, args.force)
        print(f"Encrypted {len(content)} bytes to {args.out}")
    elif args.command == "inspect":
        print(json.dumps(app.inspect(Path(args.file).read_bytes()), indent=2))
    elif args.command == "decrypt":
        opened = app.decrypt(Path(args.file).read_bytes(), _secret(args, False), replay=args.replay)
        _write(args.out, opened.content, args.force)
        if opened.seen_before:
            print(f"WARNING: this message was already opened here at {opened.seen_before}", file=sys.stderr)
        print(f"Authentic. Wrote {len(opened.content)} bytes to {args.out} (original name: {opened.filename})")
    elif args.command == "experiment":
        from .experiments import runner

        config = runner.load_config(args.config)
        reports, good = [], True
        for name in runner.EXPERIMENTS if args.name == "all" else [args.name]:
            options = {"other_pythons": args.other_python} if name == "reproducibility" else {}
            record = runner.run(app, name, config, args.out, **options)
            r = record["results"]
            good &= bool(r.get("all_passed", r.get("all_as_expected", r.get("all_identical", True))))
            reports.append(runner.markdown(record))
            print(f"{record['title']}: {record['seconds']} s, saved as {record['id']}")
        if args.report:
            args.report.write_text("# COSMOMINE experiment report\n\n" + "\n".join(reports), "utf-8", newline="\n")
        return 0 if good else 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except CosmomineError as exc:
        print(f"error ({exc.code}): {exc}", file=sys.stderr)
        return 2
    except FileExistsError as exc:
        print(f"error: {exc.filename} already exists; use --force to replace it", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc.strerror}: {exc.filename}", file=sys.stderr)
        return 2
