#!/usr/bin/env python3
"""Sincroniza SHAs fixados de GitHub Actions de ``.github/workflows/`` para ``assets/workflows/``.

O Dependabot atualiza apenas ``.github/workflows/*.yml``; os modelos entregues aos projetos ficam
em ``assets/workflows/*.yml``. Este script (exclusivo do repositório do skill; listado em
``COPY_IGNORE``) propaga os novos pins validados para os modelos e, com ``--check``, falha se
algum modelo divergir.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_USES = re.compile(
    r"^(?P<lead>[ \t]*(?:-[ \t]+)?uses:[ \t]+)"
    r"(?P<action>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)@"
    r"(?P<sha>[0-9a-f]{40})"
    r"(?P<comment>[ \t]+#[^\r\n]*)?[ \t]*$",
    re.MULTILINE,
)


def collect_pins(directory: Path) -> dict[str, tuple[str, str]]:
    """``{owner/repo: (sha, comment)}`` lidos dos workflows em ``directory``."""
    pins: dict[str, tuple[str, str]] = {}
    for path in sorted(directory.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        for match in _USES.finditer(text):
            action = match.group("action")
            sha = match.group("sha")
            comment = match.group("comment") or ""
            previous = pins.get(action)
            if previous is not None and previous[0] != sha:
                raise ValueError(f"{action}: SHAs divergentes em {directory}: {previous[0]} vs {sha} ({path.name})")
            pins[action] = (sha, comment)
    return pins


def sync_directory(source: Path, target: Path, *, check: bool = False) -> list[Path]:
    """Propaga os pins de ``source`` para ``target``; devolve os arquivos que mudaram (ou mudariam)."""
    pins = collect_pins(source)
    changed: list[Path] = []
    for path in sorted(target.glob("*.yml")):
        original = path.read_text(encoding="utf-8")

        def replace(match: re.Match[str]) -> str:
            pin = pins.get(match.group("action"))
            if pin is None:
                return match.group(0)
            sha, comment = pin
            target_comment = match.group("comment") or ""
            flag = re.search(r"[ \t]+# __IF_\w+__$", target_comment)
            suffix = flag.group(0) if flag else ""
            base_comment = comment if comment else re.sub(r"[ \t]+# __IF_\w+__$", "", target_comment)
            return f"{match.group('lead')}{match.group('action')}@{sha}{base_comment}{suffix}"

        updated = _USES.sub(replace, original)
        if updated != original:
            changed.append(path)
            if not check:
                path.write_bytes(updated.encode("utf-8"))
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync pinned GitHub Action SHAs into assets/workflows/.")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--check", action="store_true", help="Fail without writing if templates diverge.")
    args = parser.parse_args(argv)
    root = Path(args.root)
    source = root / ".github" / "workflows"
    target = root / "assets" / "workflows"
    try:
        changed = sync_directory(source, target, check=args.check)
    except ValueError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    if not changed:
        print("SHAs das actions já sincronizados entre .github/workflows/ e assets/workflows/.")
        return 0
    for path in changed:
        rel = path.relative_to(root).as_posix()
        print(f"{'divergente' if args.check else 'atualizado'}: {rel}")
    return 1 if args.check else 0


if __name__ == "__main__":
    raise SystemExit(main())
