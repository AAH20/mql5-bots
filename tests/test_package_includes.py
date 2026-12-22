"""
TDD contract for the L3 drop-in include-bundle packager.

IRON LAW: this file was written BEFORE tools/package_includes.py existed. The first run
failed at import with ModuleNotFoundError — that is the recorded RED step.

WHAT IS UNDER TEST: `package(dest, files)` copies the given sources (the risk/audit .mqh
includes) into `dest`, generates a README, and returns a manifest mapping every file it
wrote to its sha256 digest. `verify(dest, manifest)` re-hashes the destination and returns
True ONLY if every manifest entry matches.

Three properties are non-negotiable and each has its own test:
  1. A bundle is self-verifying: verify() is True immediately after package().
  2. Tamper detection is real: flipping ONE byte of ONE file makes verify() False. A verifier
     that returns True on a mutated bundle is worse than none, because it reads as a green.
  3. package() refuses to overwrite a non-empty destination unless force=True. Silently
     clobbering a hand-edited drop-in directory destroys work with no audit trail.

A fourth test runs the tool as a SUBPROCESS with PYTHONPATH removed and an unrelated cwd. Three
shipped tools in this repo previously crashed with ModuleNotFoundError on exactly that
invocation, so the standalone bootstrap is pinned by a test rather than trusted.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

import pytest

from tools.package_includes import (
    DestinationNotEmpty,
    MANIFEST_NAME,
    package,
    verify,
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, "tools", "package_includes.py")

RISK = "// risk_limits.mqh — INVARIANT: risk-gate\n#define RISK_MAX_POSITIONS 3\n"
AUDIT = "// audit_trail.mqh — INVARIANT: provenance\nvoid AuditLog(string m) {}\n"


# --------------------------------------------------------------------------- helpers


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _sources(tmp_path):
    """Two .mqh sources standing in for the risk/audit includes."""
    src = tmp_path / "includes"
    src.mkdir()
    a = src / "risk_limits.mqh"
    b = src / "audit_trail.mqh"
    a.write_text(RISK, encoding="utf-8")
    b.write_text(AUDIT, encoding="utf-8")
    return [str(a), str(b)]


# --------------------------------------------------------------------------- package


def test_package_writes_files_readme_and_a_manifest(tmp_path):
    """The bundle must contain each source, a README, and a manifest covering both."""
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"

    manifest = package(str(dest), files)

    assert (dest / "risk_limits.mqh").read_text(encoding="utf-8") == RISK
    assert (dest / "audit_trail.mqh").read_text(encoding="utf-8") == AUDIT
    assert (dest / "README.md").is_file(), "a generated README must be written"
    assert "risk_limits.mqh" in (dest / "README.md").read_text(encoding="utf-8")

    # Every written file appears in the manifest with its real digest.
    assert set(manifest) == {"risk_limits.mqh", "audit_trail.mqh", "README.md"}
    for name, digest in manifest.items():
        assert digest == _sha(dest / name), "%s digest does not match the file on disk" % name

    # The manifest is persisted too, so a bundle is verifiable without the return value.
    assert (dest / MANIFEST_NAME).is_file()
    with open(dest / MANIFEST_NAME, "r", encoding="utf-8") as fh:
        assert json.load(fh) == manifest


def test_verify_is_true_immediately_after_packaging(tmp_path):
    """A fresh bundle must self-verify — the baseline the tamper test measures against."""
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"
    manifest = package(str(dest), files)
    assert verify(str(dest), manifest) is True


def test_verify_is_false_after_mutating_one_byte_of_one_file(tmp_path):
    """Flipping a single byte of a single file must make verify() False."""
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"
    manifest = package(str(dest), files)

    target = dest / "risk_limits.mqh"
    data = bytearray(target.read_bytes())
    data[0] ^= 0x01                       # one byte, one file
    target.write_bytes(bytes(data))

    assert verify(str(dest), manifest) is False


def test_verify_is_false_when_a_manifested_file_is_missing(tmp_path):
    """A deleted file is not a verified file."""
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"
    manifest = package(str(dest), files)
    os.remove(str(dest / "audit_trail.mqh"))
    assert verify(str(dest), manifest) is False


def test_verify_is_false_when_the_readme_is_mutated(tmp_path):
    """The generated README is part of the manifest, so it is tamper-checked too."""
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"
    manifest = package(str(dest), files)
    readme = dest / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "\ninjected\n", encoding="utf-8")
    assert verify(str(dest), manifest) is False


# --------------------------------------------------------------------------- refusal


def test_package_refuses_a_non_empty_destination_without_force(tmp_path):
    """A pre-existing non-empty destination must raise, not be silently overwritten."""
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"
    dest.mkdir()
    (dest / "hand_edited.mqh").write_text("do not clobber me\n", encoding="utf-8")

    with pytest.raises(DestinationNotEmpty):
        package(str(dest), files)

    assert (dest / "hand_edited.mqh").read_text(encoding="utf-8") == "do not clobber me\n"


def test_package_overwrites_a_non_empty_destination_when_forced(tmp_path):
    """force=True is the explicit opt-in that permits the overwrite."""
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"
    dest.mkdir()
    (dest / "stale.mqh").write_text("stale\n", encoding="utf-8")

    manifest = package(str(dest), files, force=True)

    assert verify(str(dest), manifest) is True
    assert (dest / "risk_limits.mqh").is_file()


def test_an_empty_destination_directory_does_not_require_force(tmp_path):
    """An empty (or absent) destination is the normal case and must not raise."""
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"
    dest.mkdir()                          # exists, but empty
    manifest = package(str(dest), files)
    assert verify(str(dest), manifest) is True


# --------------------------------------------------------------------------- standalone


def test_tool_runs_standalone_without_pythonpath(tmp_path):
    """Run the file directly, PYTHONPATH removed, from an unrelated cwd. Must exit 0.

    This is the exact invocation that crashed three shipped tools in this repo with
    ModuleNotFoundError, so the sys.path bootstrap is verified, not assumed.
    """
    files = _sources(tmp_path)
    dest = tmp_path / "bundle"

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)           # equivalent to `env -u PYTHONPATH`

    r = subprocess.run(
        [sys.executable, TOOL, "--dest", str(dest)] + files,
        capture_output=True, text=True, cwd=str(tmp_path), env=env,
    )
    assert r.returncode == 0, "standalone run failed:\nSTDOUT:%s\nSTDERR:%s" % (r.stdout, r.stderr)
    assert "ModuleNotFoundError" not in r.stderr

    # And the standalone bundle is a real, verifiable bundle.
    with open(dest / MANIFEST_NAME, "r", encoding="utf-8") as fh:
        manifest = json.load(fh)
    assert verify(str(dest), manifest) is True
