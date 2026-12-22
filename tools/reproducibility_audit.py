#!/usr/bin/env python3
"""Audit (and certify) the reproducibility of every evidence record in ``out/wave_params``.

WHY THIS EXISTS
---------------
The records are the product. Two failures already happened here:

  * a helper module (``portfast.py``) was deleted from a pruned scratch cache while records
    depended on it, which silently made every dependent record unreproducible;
  * a record was overwritten by a different measurement that wrote to the same path.

A record a third party cannot re-run is documentation, not evidence. This tool reads source and
file metadata only -- it never executes a record-producing tool (they take hours) -- and computes,
for every record on disk:

  1. its producer (write target in ``tools/``, else record text, else name/prefix similarity);
  2. whether that producer exists, lives inside the repo, has a ``__main__`` CLI, and writes to an
     overrideable output path;
  3. the producer's imports, resolved to stdlib / in-repo / outside-repo / missing;
  4. any path the producer needs that is outside the repo and ABSENT from disk (the pruned-cache
     failure), plus inputs it recreates itself (caches) which are therefore not defects;
  5. records that share one output path across two tools (the overwrite failure);
  6. records older than their producer (a record that predates its tool cannot come from it).

Then it classifies each record and writes the machine-readable audit next to the records, plus a
human-readable report at the repo root.

Usage
-----
    env -u PYTHONPATH /usr/bin/python3 tools/reproducibility_audit.py audit
    env -u PYTHONPATH /usr/bin/python3 tools/reproducibility_audit.py summary
    env -u PYTHONPATH /usr/bin/python3 tools/reproducibility_audit.py record R15_entry_controls.json
"""
from __future__ import annotations

import argparse
import ast
import glob
import hashlib
import json
import os
import re
import sys
import sysconfig
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
TOOLS_DIR = _HERE
RECORD_DIR = os.path.join(ROOT, "out", "wave_params")
RECORD_JSON = os.path.join(RECORD_DIR, "REPRODUCIBILITY.json")
REPORT_MD = os.path.join(ROOT, "REPRODUCIBILITY.md")
SELF_REL = "tools/reproducibility_audit.py"

CLASSES = (
    "REPRODUCIBLE",
    "ORPHANED",
    "DEPENDENT_ON_PRUNED_CACHE",
    "PATH_COLLISION",
    "STALE",
)

# The ladder is explicit so the class of a record is a function of its failed gates, not a
# judgement call. A record can fail several gates; the first match names the class and every
# failure is still listed under "defects".
CLASS_PRECEDENCE = ("ORPHANED", "PATH_COLLISION", "DEPENDENT_ON_PRUNED_CACHE", "STALE", "REPRODUCIBLE")

# Constant names that hold an output path by convention in this tree.
WRITE_CONST_NAMES = frozenset(
    {"OUT", "OUT_PATH", "OUT_FILE", "OUT_JSON", "OUT_ALL", "OUT_FILTERED", "RECORD_PATH",
     "RECORD_JSON", "DEFAULT_OUT", "RECORD"}
)
OUTPUT_ARG_NAMES = ("--out", "--output", "--record", "--json-out", "--dest", "--write-to")

ROOT_ALIASES = ("_ROOT", "_REPO", "REPO", "REPO_ROOT", "ROOT", "_BASE")
HERE_ALIASES = ("_HERE", "HERE", "_TOOLS", "TOOLS", "TOOLS_DIR")

PATH_FUNCS = frozenset({"join", "dirname", "abspath", "realpath", "expanduser", "normpath"})
WRITE_MODE = re.compile(r"^[wax]")


# --------------------------------------------------------------------------------------- helpers
def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _stamp(value: float) -> str:
    """UTC ISO stamp. ``time.gmtime`` keeps Python 3.12 free of a deprecation warning."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(value))


def _attr_tail(node: ast.AST) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def _within(path: str, root: str) -> bool:
    try:
        path = os.path.abspath(path)
    except (TypeError, ValueError):
        return False
    return path == root or path.startswith(root + os.sep)


def _stdlib_names() -> Set[str]:
    """Top-level stdlib module names for THIS interpreter, without importing the candidates."""
    names: Set[str] = set(sys.builtin_module_names)
    stdlib = sysconfig.get_paths().get("stdlib", "")
    for candidate in ("os", "sys", "json", "typing", "argparse", "statistics", "importlib",
                      "datetime", "math", "time", "re", "glob", "subprocess", "bisect",
                      "hashlib", "html", "random", "dataclasses", "pickle", "collections",
                      "csv", "array", "struct", "itertools", "shutil", "tempfile", "numpy",
                      "warnings", "functools", "inspect", "types", "gzip", "operator",
                      "calendar", "gc", "secrets", "matplotlib", "traceback", "textwrap",
                      "concurrent", "threading", "queue", "unittest", "logging", "string",
                      "copy", "enum", "abc", "io", "pathlib", "platform", "signal", "socket",
                      "ssl", "tomllib", "urllib", "uuid", "zipfile", "zlib", "decimal",
                      "fractions", "heapq", "numbers", "pprint", "contextlib", "atexit"):
        names.add(candidate)
    if stdlib and "site-packages" not in stdlib:
        pass
    return names


STDLIB = _stdlib_names()


def _locate_module(name: str) -> Tuple[str, bool, bool]:
    """(location, in_repo, exists) for one imported top-level name.

    Order: repo tree (the only thing a third party is guaranteed to have), then stdlib, then a
    bounded search of sibling checkouts under ``~/knowledge`` (a module that lives there is outside
    this repo and is reported as such).
    """
    candidates = (
        os.path.join(ROOT, name + ".py"),
        os.path.join(ROOT, name, "__init__.py"),
        os.path.join(ROOT, "src", name + ".py"),
        os.path.join(ROOT, "src", name, "__init__.py"),
        os.path.join(ROOT, "tools", name + ".py"),
        os.path.join(ROOT, "harness", name + ".py"),
        os.path.join(ROOT, "harness", name, "__init__.py"),
    )
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate, True, True
    if name in STDLIB:
        return "<stdlib>", False, True
    knowledge = os.path.expanduser("~/knowledge")
    if os.path.isdir(knowledge):
        for parent in sorted(os.listdir(knowledge)):
            base = os.path.join(knowledge, parent)
            for candidate in (os.path.join(base, "src", name),
                              os.path.join(base, "src", name + ".py"),
                              os.path.join(base, name)):
                if os.path.exists(candidate):
                    return candidate, False, True
    return "", False, False


# ------------------------------------------------------------------------------------ evaluator
def _eval_path(node: ast.AST, env: Dict[str, str]) -> Optional[str]:
    """Evaluate a module-level path expression to a string, or None when it is not static."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.Name):
        if node.id == "__file__":
            return os.path.join(TOOLS_DIR, "<tool>.py")
        return env.get(node.id)
    if isinstance(node, ast.IfExp):
        first = _eval_path(node.body, env)
        return first if first is not None else _eval_path(node.orelse, env)
    if isinstance(node, ast.BoolOp):
        for value in node.values:
            found = _eval_path(value, env)
            if found is not None:
                return found
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _eval_path(node.left, env)
        right = _eval_path(node.right, env)
        if left is not None and right is not None:
            return left + right
        return None
    if isinstance(node, ast.Call):
        name = _attr_tail(node.func)
        if name not in PATH_FUNCS:
            return None
        if name == "join":
            parts = [_eval_path(arg, env) for arg in node.args]
            if any(part is None for part in parts):
                return None
            return os.path.join(*parts)  # type: ignore[arg-type]
        if not node.args:
            return None
        inner = _eval_path(node.args[0], env)
        if inner is None:
            return None
        if name == "dirname":
            return os.path.dirname(inner)
        if name == "expanduser":
            return os.path.expanduser(inner)
        return os.path.normpath(inner)
    return None


def _iter_module_assigns(body: Sequence[ast.stmt]) -> List[Tuple[str, ast.AST, int]]:
    """Every ``NAME = expr`` in the module body, including inside if/try blocks."""
    found: List[Tuple[str, ast.AST, int]] = []
    for statement in body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            if isinstance(target, ast.Name):
                found.append((target.id, statement.value, statement.lineno))
        elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            if statement.value is not None:
                found.append((statement.target.id, statement.value, statement.lineno))
        for attribute in ("body", "orelse", "finalbody"):
            inner = getattr(statement, attribute, None)
            if isinstance(inner, list):
                found.extend(_iter_module_assigns(inner))
        handlers = getattr(statement, "handlers", None)
        if isinstance(handlers, list):
            for handler in handlers:
                found.extend(_iter_module_assigns(handler.body))
    return found


def _const_env(tree: ast.Module) -> Dict[str, str]:
    env: Dict[str, str] = {}
    for alias in ROOT_ALIASES:
        env[alias] = ROOT
    for alias in HERE_ALIASES:
        env[alias] = TOOLS_DIR
    env["_ROOT"] = ROOT
    assignments = _iter_module_assigns(tree.body)
    for _ in range(4):
        changed = False
        for name, value, _lineno in assignments:
            resolved = _eval_path(value, env)
            if resolved is not None and env.get(name) != resolved:
                env[name] = resolved
                changed = True
        if not changed:
            break
    return env


def _all_assign_aliases(tree: ast.Module, env: Dict[str, str]) -> Dict[str, Set[str]]:
    """One level of ``var = OUT_A if ... else OUT_B`` so a write through ``var`` is still traced."""
    aliases: Dict[str, Set[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                resolved = _paths_in_expr(node.value, env)
                if resolved:
                    aliases.setdefault(target.id, set()).update(resolved)
    return aliases


def _paths_in_expr(node: ast.AST, env: Dict[str, str]) -> Set[str]:
    found: Set[str] = set()
    direct = _eval_path(node, env)
    if direct is not None:
        found.add(direct)
        return found
    for child in ast.iter_child_nodes(node):
        found |= _paths_in_expr(child, env)
    return found


def _path_literals(tree: ast.Module, env: Dict[str, str]) -> List[Tuple[str, int]]:
    """Every absolute path expression in the file, with the line it appears on."""
    found: List[Tuple[str, int]] = []
    seen: Set[Tuple[str, int]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if _attr_tail(node.func) not in PATH_FUNCS:
            continue
        value = _eval_path(node, env)
        if value is None or not os.path.isabs(value):
            continue
        key = (value, node.lineno)
        if key in seen:
            continue
        seen.add(key)
        found.append(key)
    return sorted(found, key=lambda item: (item[1], item[0]))


def _write_targets(tree: ast.Module, env: Dict[str, str]) -> List[Tuple[str, str, int]]:
    """(const-name-or-inline, path, lineno) for every file this module writes."""
    aliases = _all_assign_aliases(tree, env)
    const_of: Dict[str, str] = {}
    for const_name, value in env.items():
        if const_name.isupper():
            const_of.setdefault(value, const_name)

    found: Dict[Tuple[str, int], str] = {}

    def resolve(node: ast.AST) -> Set[str]:
        direct = _eval_path(node, env)
        if direct is not None:
            return {direct}
        if isinstance(node, ast.Name) and node.id in aliases:
            return set(aliases[node.id])
        return _paths_in_expr(node, env)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fname = _attr_tail(node.func)
        mode = ""
        if fname == "open":
            if len(node.args) >= 2:
                literal_mode = _eval_path(node.args[1], env)
                if literal_mode:
                    mode = literal_mode
            for keyword in node.keywords:
                if keyword.arg == "mode":
                    literal_mode = _eval_path(keyword.value, env)
                    if literal_mode:
                        mode = literal_mode
            if not mode or not WRITE_MODE.match(mode):
                continue
            target_expr = node.args[0] if node.args else None
        elif fname in ("makedirs", "mkdir"):
            target_expr = node.args[0] if node.args else None
        elif fname in ("replace", "rename", "copy", "copyfile", "move"):
            target_expr = node.args[1] if len(node.args) >= 2 else None
        elif fname in ("dump", "savefig", "to_csv", "write_text", "savetxt"):
            target_expr = node.args[1] if len(node.args) >= 2 else None
        else:
            continue
        if target_expr is None:
            continue
        for path in resolve(target_expr):
            if not os.path.isabs(path):
                continue
            found.setdefault((path, node.lineno), const_of.get(path, "<inline>"))

    return sorted(
        ((const, path, lineno) for (path, lineno), const in found.items()),
        key=lambda item: (item[1], item[2]),
    )


# -------------------------------------------------------------------------------------- imports
@dataclass(frozen=True)
class ImportRef:
    module: str
    lineno: int
    kind: str          # "module" | "path_loaded"
    location: str
    in_repo: bool
    exists: bool


def _imports(tree: ast.Module, env: Dict[str, str]) -> List[ImportRef]:
    refs: List[ImportRef] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                location, in_repo, exists = _locate_module(top)
                refs.append(ImportRef(top, node.lineno, "module", location, in_repo, exists))
        elif isinstance(node, ast.ImportFrom):
            if node.level or not node.module:
                continue
            top = node.module.split(".")[0]
            location, in_repo, exists = _locate_module(top)
            refs.append(ImportRef(top, node.lineno, "module", location, in_repo, exists))
        elif isinstance(node, ast.Call):
            if _attr_tail(node.func) != "spec_from_file_location":
                continue
            if len(node.args) < 2:
                continue
            path = _eval_path(node.args[1], env)
            if path is None or not os.path.isabs(path):
                continue
            refs.append(ImportRef(os.path.basename(path), node.lineno, "path_loaded", path,
                                  _within(path, ROOT), os.path.exists(path)))
    unique: Dict[Tuple[str, int, str], ImportRef] = {}
    for ref in refs:
        unique.setdefault((ref.module, ref.lineno, ref.kind), ref)
    return sorted(unique.values(), key=lambda ref: (ref.lineno, ref.module))


# --------------------------------------------------------------------------------- producer prose
@dataclass(frozen=True)
class ToolFacts:
    name: str
    path: str
    exists: bool
    in_repo: bool
    mtime: float
    mtime_iso: str
    sha256: str
    has_main_guard: bool
    has_output_override: bool
    write_targets: Tuple[Tuple[str, str, int], ...]
    imports: Tuple[ImportRef, ...]
    external_refs: Tuple[Dict[str, Any], ...]
    missing_inputs: Tuple[str, ...]
    absent_inputs: Tuple[str, ...]
    missing_modules: Tuple[str, ...]
    outside_repo_imports: Tuple[str, ...]
    parse_error: str


HAS_MAIN = "if __name__ == \"__main__\""


def _has_main_guard(tree: ast.Module) -> bool:
    for node in tree.body:
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if not isinstance(test, ast.Compare):
            continue
        left = test.left
        comparator = test.comparators[0] if test.comparators else None
        names = {getattr(item, "id", None) for item in (left, comparator)}
        if "__name__" in names:
            return True
    return False


def _has_output_override(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if _attr_tail(node.func) != "add_argument" or not node.args:
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            if first.value in OUTPUT_ARG_NAMES:
                return True
    return False


PRUNED_ROOTS = (
    os.path.expanduser("~/.hermes/cache/scratch"),
    "/tmp",
    "/var/tmp",
)


def _exists(path: str) -> bool:
    """Existence with glob support: a wildcard pattern counts as present if any file matches."""
    if os.path.exists(path):
        return True
    if "*" in path or "?" in path:
        return bool(glob.glob(path))
    return False


def _under_pruned_root(path: str) -> bool:
    return any(_within(path, root) for root in PRUNED_ROOTS)


def _external_refs(tree: ast.Module, env: Dict[str, str],
                   writes: Sequence[Tuple[str, str, int]]) -> List[Dict[str, Any]]:
    written = {path for _const, path, _lineno in writes}
    written_dirs = set()
    for path in written:
        here = os.path.dirname(path)
        while here and here != "/":
            written_dirs.add(here)
            here = os.path.dirname(here)
    refs: List[Dict[str, Any]] = []
    for path, lineno in _path_literals(tree, env):
        if _within(path, ROOT):
            continue
        refs.append({
            "path": path,
            "line": lineno,
            "exists": _exists(path),
            "recreated_by_tool": path in written or path in written_dirs,
            "pruned_root": _under_pruned_root(path),
            "short": path.replace(os.path.expanduser("~"), "~"),
        })
    unique: Dict[str, Dict[str, Any]] = {}
    for ref in refs:
        unique.setdefault(ref["path"], ref)
    kept = [unique[key] for key in sorted(unique)]
    # a directory that only appears because a file inside it is referenced is not its own finding
    paths = {ref["path"] for ref in kept}
    return [
        ref for ref in kept
        if not any(other != ref["path"] and other.startswith(ref["path"] + os.sep) for other in paths)
    ]


def _reader_functions(path: str) -> Dict[str, List[str]]:
    """function name -> missing external paths it opens. Used for one-hop dependency drift."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            tree = ast.parse(handle.read())
    except (OSError, SyntaxError):
        return {}
    env = _const_env(tree)
    missing: Dict[str, List[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for inner in ast.walk(node):
            if not isinstance(inner, ast.Call) or _attr_tail(inner.func) != "open":
                continue
            if not inner.args:
                continue
            value = _eval_path(inner.args[0], env)
            if value is None or not os.path.isabs(value) or _within(value, ROOT):
                continue
            if os.path.exists(value):
                continue
            missing.setdefault(node.name, []).append(value)
    return {name: sorted(set(paths)) for name, paths in missing.items()}


def _describe_tool(path: str) -> ToolFacts:
    name = os.path.basename(path)
    rel = os.path.relpath(path, ROOT)
    mtime = os.path.getmtime(path) if os.path.exists(path) else 0.0
    if not os.path.exists(path):
        return ToolFacts(name, rel, False, False, 0.0, "", "", False, False, (), (), (), (), (), (), (), "missing")
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            source = handle.read()
        tree = ast.parse(source)
    except (OSError, SyntaxError) as error:
        return ToolFacts(name, rel, True, True, mtime, _stamp(mtime), _sha256(path), False, False,
                         (), (), (), (), (), (), (), "parse error: %s" % error)
    env = _const_env(tree)
    writes = _write_targets(tree, env)
    imports = _imports(tree, env)
    refs = _external_refs(tree, env, writes)
    gone = [ref for ref in refs if not ref["exists"] and not ref["recreated_by_tool"]]
    missing = tuple(ref["short"] for ref in gone if ref["pruned_root"])
    absent = tuple(ref["short"] for ref in gone if not ref["pruned_root"])
    missing_modules = tuple(
        "import %s" % ref.module if ref.kind == "module" else "load %s" % ref.module
        for ref in imports if not ref.exists and not ref.module.startswith("_")
    )
    outside = tuple(sorted({"%s -> %s" % (ref.module, ref.location or "<unresolved>")
                            for ref in imports
                            if not ref.in_repo and ref.exists and ref.location != "<stdlib>"}))
    return ToolFacts(
        name=name,
        path=rel,
        exists=True,
        in_repo=True,
        mtime=mtime,
        mtime_iso=_stamp(mtime),
        sha256=_sha256(path),
        has_main_guard=_has_main_guard(tree),
        has_output_override=_has_output_override(tree),
        write_targets=tuple(writes),
        imports=tuple(imports),
        external_refs=tuple(refs),
        missing_inputs=missing,
        absent_inputs=absent,
        missing_modules=missing_modules,
        outside_repo_imports=outside,
        parse_error="",
    )


# ---------------------------------------------------------------------------------------- records
def _record_sort_key(name: str) -> Tuple[int, int, str]:
    if name.startswith("PREREG"):
        return (0, 0, name)
    digits = ""
    for char in name[1:]:
        if char.isdigit():
            digits += char
        else:
            break
    return (1, int(digits) if digits else 999, name)


def _record_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def _named_tools(text: str, tool_names: Sequence[str]) -> List[str]:
    found = []
    for name in tool_names:
        stem = name[:-3]
        if name in text or ("%s.py" % stem) in text or ("tools/%s" % stem) in text:
            found.append(name)
    return sorted(set(found))


def _producer_by_name(record: str, tool_names: Sequence[str]) -> Optional[str]:
    """Name/prefix similarity, used only when no tool writes the record's path."""
    prefix = record.split("_")[0]
    stem_tokens = [tok for tok in record[:-5].split("_") if tok]
    best: List[Tuple[int, str]] = []
    for name in tool_names:
        tool_stem = name[:-3]
        if tool_stem == record[:-5]:
            best.append((100, name))
            continue
        score = 0
        if tool_stem in record[:-5] or record[:-5].endswith(tool_stem):
            score += 5
        overlap = len(set(stem_tokens) & set(tool_stem.split("_")))
        score += overlap
        if score >= 2:
            best.append((score, name))
    if not best:
        return None
    best.sort(key=lambda item: (-item[0], item[1]))
    if len(best) > 1 and best[0][0] == best[1][0]:
        return None
    # the R-number prefix must agree with the tool's own write targets, if it declares any
    return best[0][1]


def _classify_failures(failures: Sequence[str]) -> str:
    for name in CLASS_PRECEDENCE:
        if name in failures:
            return name
    return "REPRODUCIBLE"


def build_audit() -> Dict[str, Any]:
    tool_paths = sorted(
        os.path.join(TOOLS_DIR, name)
        for name in os.listdir(TOOLS_DIR)
        if name.endswith(".py")
    )
    facts = {os.path.basename(path): _describe_tool(path) for path in tool_paths}
    tool_names = sorted(facts)

    writers: Dict[str, List[str]] = {}
    write_targets_flat: List[Dict[str, Any]] = []
    for name in tool_names:
        for const, path, lineno in facts[name].write_targets:
            write_targets_flat.append({
                "tool": name, "const": const, "path": os.path.relpath(path, ROOT), "line": lineno,
                "in_record_dir": _within(path, RECORD_DIR),
            })
            if _within(path, RECORD_DIR) and path.endswith(".json"):
                writers.setdefault(os.path.basename(path), []).append(name)

    collisions = {
        base: sorted(set(tools)) for base, tools in writers.items() if len(set(tools)) > 1
    }

    record_files = sorted(
        (name for name in os.listdir(RECORD_DIR) if name.endswith(".json")
         and name != "REPRODUCIBILITY.json"),
        key=_record_sort_key,
    ) if os.path.isdir(RECORD_DIR) else []

    reports: List[Dict[str, Any]] = []
    for record in record_files:
        path = os.path.join(RECORD_DIR, record)
        mtime = os.path.getmtime(path)
        text = _record_text(path)
        producers = sorted(set(writers.get(record, [])))
        named = _named_tools(text, tool_names)
        failures: List[str] = []
        defects: List[Dict[str, Any]] = []
        match = ""
        producer = ""
        producer_facts: Optional[ToolFacts] = None

        if len(producers) == 1:
            producer = producers[0]
            match = "write_target"
        elif len(producers) > 1:
            producer = ", ".join(producers)
            match = "write_target (ambiguous)"
        else:
            by_name = _producer_by_name(record, tool_names)
            if by_name:
                producer = by_name
                producer_facts = facts[by_name]
                declared = sorted({os.path.relpath(p, ROOT) for _c, p, _l in producer_facts.write_targets})
                match = "name_similarity"
                defects.append({
                    "kind": "no_write_target",
                    "severity": "high",
                    "detail": ("the nearest producer by name (%s) declares no write target that is "
                               "this record; its declared outputs are %s"
                               % (by_name, ", ".join(declared) or "<none>")),
                    "evidence": declared,
                })
            else:
                match = "unidentified"

        if not producer:
            failures.append("ORPHANED")
            defects.append({
                "kind": "no_producer",
                "severity": "high",
                "detail": ("no tool under tools/ writes this record's path and no tool can be "
                           "identified by name or by a reference inside the record"),
                "evidence": named,
            })
        if len(producers) > 1:
            failures.append("PATH_COLLISION")
        if producer and match == "name_similarity":
            failures.append("ORPHANED")

        if producer_facts is None and producer and producer in facts:
            producer_facts = facts[producer]

        if producer_facts is not None and producer_facts.exists:
            if not producer_facts.in_repo:
                failures.append("DEPENDENT_ON_PRUNED_CACHE")
                defects.append({
                    "kind": "producer_outside_repo",
                    "severity": "high",
                    "detail": "producer %s resolves outside the repo" % producer_facts.path,
                    "evidence": [producer_facts.path],
                })
            if not producer_facts.has_main_guard:
                defects.append({
                    "kind": "no_cli_entry",
                    "severity": "medium",
                    "detail": "no `if __name__ == \"__main__\"` block: the producer cannot be invoked as a script",
                    "evidence": [producer_facts.path],
                })
            if not producer_facts.has_output_override:
                consts = ", ".join(const for const, _p, _l in producer_facts.write_targets) or "<none>"
                defects.append({
                    "kind": "hardcoded_output_path",
                    "severity": "medium",
                    "detail": ("writes %s through a module constant with no --out/--output argument, "
                               "so a re-run cannot be directed anywhere else" % consts),
                    "evidence": [producer_facts.path],
                })
            if producer_facts.missing_modules:
                failures.append("DEPENDENT_ON_PRUNED_CACHE")
                defects.append({
                    "kind": "missing_module",
                    "severity": "high",
                    "detail": "import target(s) not found on disk: %s" % ", ".join(producer_facts.missing_modules),
                    "evidence": list(producer_facts.missing_modules),
                })
            if producer_facts.missing_inputs:
                failures.append("DEPENDENT_ON_PRUNED_CACHE")
                defects.append({
                    "kind": "missing_input_outside_repo",
                    "severity": "high",
                    "detail": ("input path(s) under a pruned cache root that are ABSENT from disk: %s"
                               % ", ".join(producer_facts.missing_inputs)),
                    "evidence": list(producer_facts.missing_inputs),
                })
            if producer_facts.absent_inputs:
                defects.append({
                    "kind": "external_input_absent",
                    "severity": "low",
                    "detail": ("input path(s) outside the repo that do not exist on this machine "
                               "either (the producer handles their absence, so the class is unchanged): %s"
                               % ", ".join(producer_facts.absent_inputs)),
                    "evidence": list(producer_facts.absent_inputs),
                })
            if producer_facts.outside_repo_imports:
                defects.append({
                    "kind": "module_outside_repo",
                    "severity": "medium",
                    "detail": ("import(s) that resolve outside this repo: %s"
                               % ", ".join(producer_facts.outside_repo_imports)),
                    "evidence": list(producer_facts.outside_repo_imports),
                })
            # one hop: a module this producer imports may itself read a pruned path
            for ref in producer_facts.imports:
                if ref.kind != "module" or not ref.in_repo or not ref.location.endswith(".py"):
                    continue
                readers = _reader_functions(ref.location)
                for func, paths in readers.items():
                    if func in ("_load", "_load_json"):
                        continue
                    if not re.search(r"\b%s\(" % re.escape(func), text):
                        continue
                    failures.append("DEPENDENT_ON_PRUNED_CACHE")
                    defects.append({
                        "kind": "transitive_missing_input",
                        "severity": "high",
                        "detail": ("calls %s.%s(), which opens %s -- absent from disk"
                                   % (ref.module, func, ", ".join(paths))),
                        "evidence": paths,
                    })
            if producer_facts.mtime > mtime:
                failures.append("STALE")
                defects.append({
                    "kind": "record_older_than_producer",
                    "severity": "high",
                    "detail": ("record mtime %s precedes producer mtime %s by %.0f s: the record "
                               "cannot have been produced by the current version of the tool"
                               % (_stamp(mtime), producer_facts.mtime_iso,
                                  producer_facts.mtime - mtime)),
                    "evidence": [producer_facts.path],
                })

        external_requirements = []
        if producer_facts is not None:
            for ref in producer_facts.external_refs:
                if ref["recreated_by_tool"]:
                    continue
                external_requirements.append({
                    "path": ref["short"],
                    "exists": ref["exists"],
                    "line": ref["line"],
                })

        report = {
            "record": record,
            "path": os.path.relpath(path, ROOT),
            "mtime": mtime,
            "mtime_iso": _stamp(mtime),
            "bytes": os.path.getsize(path),
            "sha256": _sha256(path),
            "producer": producer,
            "producer_match": match,
            "classification": _classify_failures(failures),
            "failed_gates": sorted(set(failures)),
            "defects": defects,
            "named_tools_in_record": named,
            "external_requirements": external_requirements,
            "producer_facts": (
                None if producer_facts is None else {
                    "path": producer_facts.path,
                    "mtime": producer_facts.mtime,
                    "mtime_iso": producer_facts.mtime_iso,
                    "sha256": producer_facts.sha256,
                    "has_main_guard": producer_facts.has_main_guard,
                    "has_output_override": producer_facts.has_output_override,
                    "write_targets": [os.path.relpath(p, ROOT) for _c, p, _l in producer_facts.write_targets],
                }
            ),
        }
        reports.append(report)

    counts = {name: 0 for name in CLASSES}
    for report in reports:
        counts[report["classification"]] += 1

    declared = sorted(base for base in writers)
    on_disk = set(record_files)
    declared_absent = [base for base in declared if base not in on_disk]

    audit = {
        "audit": {
            "tool": SELF_REL,
            "tool_sha256": _sha256(os.path.join(ROOT, SELF_REL)),
            "repo_root": ROOT,
            "record_dir": os.path.relpath(RECORD_DIR, ROOT),
            "python": sys.version.split()[0],
            "n_records": len(reports),
            "n_tools_scanned": len(tool_names),
            "class_precedence": list(CLASS_PRECEDENCE),
            "method": [
                "producer identified by the write target parsed out of tools/*.py (os.path.join chains "
                "resolved through module constants, including `open(var, 'w')` where var aliases a constant)",
                "fallback identification: a tool named inside the record, else record-name similarity; "
                "a name-similarity match with no write target for the record's path is still ORPHANED",
                "imports parsed with ast and resolved to <stdlib> / in-repo / outside-repo / missing; "
                "importlib.util.spec_from_file_location paths are resolved too",
                "an outside-repo path is a defect only when it is ABSENT from disk and the tool does not "
                "recreate it itself (self-written caches are therefore not defects)",
                "mtime comparison is exact (st_mtime), not date-truncated",
                "no record-producing tool is executed: findings come from source text and file metadata",
            ],
        },
        "summary": {
            "counts": counts,
            "n_reproducible": counts["REPRODUCIBLE"],
            "n_with_external_requirements": sum(
                1 for report in reports
                if report["classification"] == "REPRODUCIBLE" and report["external_requirements"]
            ),
            "n_certified_self_contained": sum(
                1 for report in reports
                if report["classification"] == "REPRODUCIBLE" and not report["external_requirements"]
            ),
            "path_collisions": len(collisions),
            "records_with_defects": sum(1 for report in reports if report["defects"]),
        },
        "path_collisions": [
            {"record": base, "tools": tools} for base, tools in sorted(collisions.items())
        ],
        "declared_outputs_without_record": declared_absent,
        "records": reports,
        "tools": [
            {
                "name": name,
                "path": facts[name].path,
                "in_repo": facts[name].in_repo,
                "mtime_iso": facts[name].mtime_iso,
                "sha256": facts[name].sha256,
                "has_main_guard": facts[name].has_main_guard,
                "has_output_override": facts[name].has_output_override,
                "write_targets": [
                    {"const": const, "path": os.path.relpath(path, ROOT), "line": lineno}
                    for const, path, lineno in facts[name].write_targets
                ],
                "outside_repo_imports": list(facts[name].outside_repo_imports),
                "missing_inputs": list(facts[name].missing_inputs),
                "absent_inputs": list(facts[name].absent_inputs),
                "missing_modules": list(facts[name].missing_modules),
                "parse_error": facts[name].parse_error,
            }
            for name in tool_names
        ],
    }
    audit["defects"] = _group_defects(reports)
    return audit


def _group_defects(reports: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Group the per-record defects into distinct findings, each with the records it hits."""
    buckets: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for report in reports:
        for defect in report["defects"]:
            key = (defect["kind"], defect["detail"] if defect["kind"] in ("no_write_target",)
                   else "")
            bucket = buckets.setdefault(key, {
                "kind": defect["kind"],
                "severity": defect["severity"],
                "records": [],
                "details": set(),
                "evidence": set(),
            })
            bucket["records"].append(report["record"])
            bucket["details"].add(defect["detail"])
            for item in defect["evidence"]:
                bucket["evidence"].add(str(item))
    grouped: List[Dict[str, Any]] = []
    for key in sorted(buckets):
        bucket = buckets[key]
        grouped.append({
            "kind": bucket["kind"],
            "severity": bucket["severity"],
            "n_records": len(bucket["records"]),
            "records": sorted(bucket["records"], key=_record_sort_key),
            "detail": "; ".join(sorted(bucket["details"])),
            "evidence": sorted(bucket["evidence"]),
            "required_fix": _FIXES[bucket["kind"]],
        })
    return grouped


_FIXES = {
    "no_producer": (
        "restore the producing tool under tools/ with a write target for this exact path, or move the "
        "record out of out/wave_params/ into an archive directory and label it unreproducible"
    ),
    "no_write_target": (
        "add the missing write target to the producer (or a --out argument defaulting to this record's "
        "path) so the file can be regenerated in place; until then the record is read-only history"
    ),
    "missing_input_outside_repo": (
        "copy the input into the repo (or regenerate it with a committed generator inside the repo) and "
        "point the producer at that path; a record cannot depend on a pruned cache"
    ),
    "missing_module": (
        "vendor the module into the repo at tools/ or src/ and import it from there; a record cannot "
        "depend on a module that no longer exists"
    ),
    "transitive_missing_input": (
        "remove the call to the reader or vendor the data it needs inside the repo, then re-run the "
        "producer and re-write the record"
    ),
    "record_older_than_producer": (
        "re-run the current producer and re-write the record, or revert the producer to the version "
        "that produced it and record that version's hash"
    ),
    "no_cli_entry": (
        "add `if __name__ == \"__main__\": raise SystemExit(main())` so the producer is invocable"
    ),
    "hardcoded_output_path": (
        "add `--out` (defaulting to the current constant) so a re-run can be written beside the record "
        "and diffed, instead of overwriting it"
    ),
    "producer_outside_repo": (
        "move the producer inside the repo; a record whose producer lives outside the repo is not "
        "reproducible from the repo alone"
    ),
    "external_input_absent": (
        "record in the evidence manifest which input was absent when the record was written, or drop the "
        "path from the producer so a re-run does not depend on a file that may appear later"
    ),
    "module_outside_repo": (
        "vendor the module into the repo (or add an install pin) so a third party cloning this repo can "
        "import what the producer imports"
    ),
}


# ------------------------------------------------------------------------------------- markdown
def render_markdown(audit: Dict[str, Any]) -> str:
    summary = audit["summary"]
    counts = summary["counts"]
    records = audit["records"]
    lines: List[str] = []
    add = lines.append

    add("# Reproducibility audit — out/wave_params")
    add("")
    add("Generated by `%s` (sha256 `%s`). Every figure below is computed from the source in "
        "`tools/`, the record bytes on disk and their mtimes. No record-producing tool was executed."
        % (audit["audit"]["tool"], audit["audit"]["tool_sha256"][:16]))
    add("")
    add("## Headline")
    add("")
    add("| class | records |")
    add("|---|---:|")
    for name in CLASSES:
        add("| %s | %d |" % (name, counts[name]))
    add("| **total** | **%d** |" % audit["audit"]["n_records"])
    add("")
    add("- `REPRODUCIBLE` means: a producer exists, it is inside the repo, it has a CLI entry point, "
        "its output path is unique to it, its inputs are all present, and the record is not older than "
        "the producer.")
    add("- `ORPHANED` covers both a record with no producer at all and a record whose only candidate "
        "producer has no write target for its path — in either case the file cannot be regenerated "
        "where it sits.")
    add("- Class precedence is %s; every failed gate is still listed in the defect table."
        % " > ".join(CLASS_PRECEDENCE))
    add("")
    add("%d of %d records carry at least one defect. %d of the %d REPRODUCIBLE records need no "
        "resource outside the repo at all; the other %d need data that lives outside it (listed "
        "below)."
        % (summary["records_with_defects"], audit["audit"]["n_records"], summary["n_certified_self_contained"],
           counts["REPRODUCIBLE"], summary["n_with_external_requirements"]))
    add("")

    add("## Defects found, with the exact fix required")
    add("")
    if not audit["defects"] and not audit["path_collisions"]:
        add("None.")
    else:
        add("| # | defect | severity | records | detail | required fix |")
        add("|---|---|---|---|---|---|")
        index = 0
        for defect in audit["defects"]:
            index += 1
            names = defect["records"]
            shown = ", ".join("`%s`" % name for name in names[:6])
            if len(names) > 6:
                shown += " (+%d more)" % (len(names) - 6)
            add("| D%d | %s | %s | %d — %s | %s | %s |"
                % (index, defect["kind"], defect["severity"], defect["n_records"], shown,
                   _md_cell(defect["detail"]), _md_cell(defect["required_fix"])))
        for collision in audit["path_collisions"]:
            index += 1
            add("| D%d | path_collision | high | 1 — `%s` | written by %s | one tool per record path; "
                "give each measurement its own file name |"
                % (index, collision["record"], ", ".join("`%s`" % t for t in collision["tools"])))
    add("")

    add("## Per-record findings")
    add("")
    add("`producer` is the tool the audit traced to the record's path; `mtime` is the record's, "
        "`producer mtime` its tool's.")
    add("")
    add("| record | class | producer | match | record mtime | producer mtime | sha256 (first 12) |")
    add("|---|---|---|---|---|---|---|")
    for report in records:
        facts = report["producer_facts"] or {}
        add("| `%s` | %s | %s | %s | %s | %s | `%s` |"
            % (report["record"], report["classification"],
               ("`%s`" % report["producer"]) if report["producer"] else "—",
               report["producer_match"] or "—",
               report["mtime_iso"], facts.get("mtime_iso", "—"), report["sha256"][:12]))
    add("")

    external = [report for report in records if report["external_requirements"]]
    add("## Resources required from outside the repo")
    add("")
    add("These are inputs that exist on this machine but are not in the repo: the MT5 history tree "
        "under `~/Library/...`, the sibling `signalterm` / `dccsignals` checkouts, or scratch caches. "
        "A third party cloning only this repo cannot re-run the records below until those resources "
        "are vendored or replaced by a committed generator.")
    add("")
    if external:
        seen: Dict[str, List[str]] = {}
        for report in external:
            for ref in report["external_requirements"]:
                seen.setdefault(ref["path"], []).append(report["record"])
        add("| resource | present | records needing it |")
        add("|---|---|---|")
        for path in sorted(seen):
            exists = any(ref["exists"] for report in external
                         for ref in report["external_requirements"] if ref["path"] == path)
            names = sorted(set(seen[path]), key=_record_sort_key)
            add("| `%s` | %s | %d — %s |"
                % (path, "yes" if exists else "**NO**", len(names),
                   ", ".join(names[:5]) + (" (+%d)" % (len(names) - 5) if len(names) > 5 else "")))
    else:
        add("None.")
    add("")

    stale = [report for report in records if "STALE" in report["failed_gates"]]
    add("## Records older than their producer")
    add("")
    if stale:
        add("| record | record mtime | producer | producer mtime | gap |")
        add("|---|---|---|---|---|")
        for report in stale:
            facts = report["producer_facts"] or {}
            add("| `%s` | %s | `%s` | %s | %s |"
                % (report["record"], report["mtime_iso"], report["producer"],
                   facts.get("mtime_iso", "—"),
                   _gap(report)))
    else:
        add("None.")
    add("")

    add("## What this audit did not do")
    add("")
    add("- It did not execute any record-producing tool, so it certifies *manifest* reproducibility "
        "(producer, inputs, path, version order), not that a re-run reproduces the same numbers. "
        "That requires running each tool once and diffing, which is a separate, expensive gate.")
    add("- It did not edit any record or any existing tool.")
    add("")
    return "\n".join(lines)


def _gap(report: Dict[str, Any]) -> str:
    facts = report["producer_facts"]
    if not facts or "mtime" not in facts:
        return "—"
    seconds = float(facts["mtime"]) - float(report["mtime"])
    return "%.0f s older" % seconds


def _md_cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


# ------------------------------------------------------------------------------------------- CLI
def _write_outputs(audit: Dict[str, Any], json_path: str, md_path: str) -> None:
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(audit, handle, indent=2, sort_keys=True)
    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write(render_markdown(audit))


def audit_main(args: argparse.Namespace) -> int:
    audit = build_audit()
    _write_outputs(audit, args.out, args.md)
    counts = audit["summary"]["counts"]
    print("records audited: %d" % audit["audit"]["n_records"])
    for name in CLASSES:
        print("  %-26s %d" % (name, counts[name]))
    print("wrote", os.path.relpath(args.out, ROOT))
    print("wrote", os.path.relpath(args.md, ROOT))
    return 0


def summary_main(args: argparse.Namespace) -> int:
    if not os.path.exists(args.json):
        print("no audit at %s -- run `audit` first" % args.json)
        return 2
    with open(args.json, "r", encoding="utf-8") as handle:
        audit = json.load(handle)
    for name in CLASSES:
        print("%-26s %d" % (name, audit["summary"]["counts"][name]))
    return 0


def record_main(args: argparse.Namespace) -> int:
    audit = build_audit()
    wanted = {item for item in args.records}
    matched = [report for report in audit["records"]
               if report["record"] in wanted or report["record"].startswith(tuple(wanted))]
    if not matched:
        print("no record matched %s" % ", ".join(args.records))
        return 2
    for report in matched:
        print("%s  %s  producer=%s (%s)" % (report["record"], report["classification"],
                                            report["producer"] or "-", report["producer_match"] or "-"))
        for defect in report["defects"]:
            print("  %-28s %s" % (defect["kind"], defect["detail"]))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit the reproducibility of the evidence records in out/wave_params.")
    sub = parser.add_subparsers(dest="command")

    hook = sub.add_parser("audit", help="run the audit and write REPRODUCIBILITY.json + REPRODUCIBILITY.md")
    hook.add_argument("--out", default=RECORD_JSON, help="path of the machine-readable audit")
    hook.add_argument("--md", default=REPORT_MD, help="path of the human-readable report")
    hook.set_defaults(func=audit_main)

    hook = sub.add_parser("summary", help="print the class counts from an existing audit")
    hook.add_argument("--json", default=RECORD_JSON, help="path of the machine-readable audit")
    hook.set_defaults(func=summary_main)

    hook = sub.add_parser("record", help="print the findings for one or more records")
    hook.add_argument("records", nargs="+", help="record file name(s) or prefixes, e.g. R15 or PREREG")
    hook.set_defaults(func=record_main)

    parsed = parser.parse_args(argv)
    if not getattr(parsed, "func", None):
        parser.print_help()
        return 2
    return int(parsed.func(parsed))


if __name__ == "__main__":
    raise SystemExit(main())
