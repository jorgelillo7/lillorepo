#!/usr/bin/env python3
"""Does every first-party import resolve inside a service's built image?

    python3 scripts/check_image_imports.py packages/biwenger_tools/api [more module dirs ...]

For each module directory (one with a `python_service` or `python_job` in its
BUILD.bazel), builds its image layers with Bazel, unpacks the core, package and
code layers into a temporary tree laid out as the container's `/app` (with
`core_srcs.tar` extracted, as the entrypoint does), and checks that every
`core.*` and `packages.*` import in the non-test sources names a module or
package present in that tree. Exits 1 and lists what is missing.

Bazel's test sandbox resolves a dependency the image lacks, so tests can pass
while the container dies at import; this checks the image itself. Use it after
moving code between `core` and a package, or after editing `package_srcs`.
"""

import ast
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

LAYERS = ("core", "package", "code")


def build(module: str) -> list[Path]:
    """Build the module's layers; return the tar files that exist."""
    name = Path(module).name
    targets = [f"//{module}:{name}_{layer}_layer" for layer in LAYERS]
    subprocess.run(
        ["bazel", "build", "--keep_going", *targets], check=False, capture_output=True
    )
    out = Path("bazel-bin") / module
    return [
        out / f"{name}_{layer}_layer.tar"
        for layer in LAYERS
        if (out / f"{name}_{layer}_layer.tar").exists()
    ]


def assemble(tars: list[Path], root: Path) -> Path:
    for tar in tars:
        with tarfile.open(tar) as t:
            t.extractall(root, filter="data")
    app = root / "app"
    core = app / "core_srcs.tar"
    if core.exists():
        with tarfile.open(core) as t:
            t.extractall(app, filter="data")
        core.unlink()
    return app


def exists(app: Path, dotted: str) -> bool:
    path = app.joinpath(*dotted.split("."))
    return (
        path.with_suffix(".py").exists()
        or (path / "__init__.py").exists()
        or path.is_dir()
    )


def missing_imports(app: Path) -> list[tuple[str, str]]:
    missing = set()
    for source in app.rglob("*.py"):
        if "/tests/" in str(source):
            continue
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                # `from a.b import c` is fine when either a.b or a.b.c exists.
                names = [node.module]
            else:
                continue
            for dotted in names:
                if dotted.split(".")[0] in ("core", "packages") and not exists(
                    app, dotted
                ):
                    missing.add((str(source.relative_to(app)), dotted))
    return sorted(missing)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    failed = False
    for module in sys.argv[1:]:
        module = module.strip("/").removeprefix("//")
        tars = build(module)
        if not tars:
            print(f"{module}: no image layers built")
            failed = True
            continue
        with tempfile.TemporaryDirectory() as tmp:
            missing = missing_imports(assemble(tars, Path(tmp)))
        print(f"{module}: {'OK' if not missing else f'{len(missing)} missing'}")
        for source, dotted in missing:
            print(f"  {source}: {dotted}")
        failed |= bool(missing)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
