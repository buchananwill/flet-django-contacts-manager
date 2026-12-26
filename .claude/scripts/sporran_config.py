"""What differs between the repositories that wear sporran: `.claude/sporran.json`, read by every vendored script.

A vendored file is the same everywhere, so anything a repository needs to set lives in this file instead. Every key is
optional; the defaults are below. An unknown key is an error, so a misspelling cannot pass silently.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path(".claude") / "sporran.json"

DEFAULTS: dict = {
    "packs": ["core"],
    "paths": {
        "scripts": "Scripts",  # where the packs' scripts are vendored
        "notes": "Notes",  # the notes corpus
        "meta": None,  # the registries and the id table; default <notes>/meta
        "arc_pointer": ".claude/journal-arc.txt",  # this worktree's current arc; git-ignore it
    },
    "notes": {
        "areas": ["meta"],
        "evidence_roots": ["tests"],  # searched for verified_by filters
        "evidence_extensions": [".c", ".cc", ".cpp", ".cs", ".cxx", ".h", ".hpp", ".ini", ".inl", ".js", ".json",
                                ".jsx", ".kt", ".md", ".mjs", ".py", ".sql", ".ts", ".tsx", ".txt", ".yaml", ".yml"],
        "evidence_skip_dirs": ["node_modules", "dist", "build", "out", "coverage"],
        "vendored_trees": [],  # note folders whose ISSUE- files are another project's
    },
    "rules": {
        "clang_rules": None,  # a .clang-rules file whose rules a skill may mark *(enforced)*
        "clang_ruleset": None,  # the ruleset in it that holds this repository's style rules
    },
    "not_held": [],  # skills and agents the harness names on purpose without holding them, such as one it forbids
}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    """One repository's settings. Relative paths keep their written spelling, for messages and git arguments."""

    root: Path
    packs: tuple[str, ...]
    scripts: Path
    notes: Path
    meta: Path
    arc_pointer: Path
    areas: frozenset[str]
    evidence_roots: tuple[Path, ...]
    evidence_extensions: frozenset[str]
    evidence_skip_dirs: frozenset[str]
    vendored_trees: tuple[str, ...]
    clang_rules: Path | None
    clang_ruleset: str | None
    not_held: frozenset[str]

    @property
    def notes_root(self) -> Path:
        return self.root / self.notes

    @property
    def meta_root(self) -> Path:
        return self.root / self.meta

    @property
    def arc_registry(self) -> Path:
        return self.meta / "arc-registry.md"

    @property
    def ruleset_registry(self) -> Path:
        return self.meta / "ruleset-registry.md"

    @property
    def id_table(self) -> Path:
        return self.meta / "journal-ids.csv"


def find_root(start: Path) -> Path | None:
    """The nearest directory at or above `start` that wears sporran."""
    start = start.resolve()
    return next((d for d in [start, *start.parents] if (d / CONFIG_PATH).is_file()), None)


def locate(start: Path) -> Config:
    root = find_root(start)
    if root is None:
        raise ConfigError(f"no {CONFIG_PATH.as_posix()} found at or above {start}; pass --root")
    return load(root)


def load(root: Path) -> Config:
    """The settings of the repository at `root`; a repository with no config file gets the defaults."""
    path = root / CONFIG_PATH
    raw: dict = {}
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            raise ConfigError(f"{path} is not valid JSON: {exc}") from exc
    return parse(root, raw)


def parse(root: Path, raw: dict) -> Config:
    if not isinstance(raw, dict):
        raise ConfigError(f"{CONFIG_PATH.as_posix()} must hold a JSON object")
    unknown = sorted(set(raw) - set(DEFAULTS))
    if unknown:
        raise ConfigError(f"{CONFIG_PATH.as_posix()}: unknown key(s): {', '.join(unknown)}")
    paths, notes, rules = (_section(raw, name) for name in ("paths", "notes", "rules"))
    for key in ("scripts", "notes", "arc_pointer"):
        _relative(f"paths.{key}", paths[key])
    meta = paths["meta"] or f"{paths['notes']}/meta"
    _relative("paths.meta", meta)
    if not Path(meta).is_relative_to(Path(paths["notes"])):
        raise ConfigError(f"{CONFIG_PATH.as_posix()}: 'paths.meta' must be the notes folder or a folder inside it")
    if rules["clang_rules"] is not None:
        _relative("rules.clang_rules", rules["clang_rules"])
    for name in ("areas", "evidence_roots", "evidence_extensions", "evidence_skip_dirs", "vendored_trees"):
        _strings(f"notes.{name}", notes[name])
    for evidence_root in notes["evidence_roots"]:
        _relative("notes.evidence_roots", evidence_root)
    if "meta" not in notes["areas"]:
        raise ConfigError(f"{CONFIG_PATH.as_posix()}: 'notes.areas' must include 'meta', the registries' own area")
    lists = {name: raw.get(name, DEFAULTS[name]) for name in ("packs", "not_held")}
    for name, value in lists.items():
        _strings(name, value)
    return Config(
        root=root,
        packs=tuple(lists["packs"]),
        scripts=Path(paths["scripts"]),
        notes=Path(paths["notes"]),
        meta=Path(meta),
        arc_pointer=Path(paths["arc_pointer"]),
        areas=frozenset(notes["areas"]),
        evidence_roots=tuple(Path(p) for p in notes["evidence_roots"]),
        evidence_extensions=frozenset(e.lower() for e in notes["evidence_extensions"]),
        evidence_skip_dirs=frozenset(notes["evidence_skip_dirs"]),
        vendored_trees=tuple(t.rstrip("/") + "/" for t in notes["vendored_trees"]),
        clang_rules=Path(rules["clang_rules"]) if rules["clang_rules"] else None,
        clang_ruleset=rules["clang_ruleset"],
        not_held=frozenset(lists["not_held"]),
    )


def _section(raw: dict, name: str) -> dict:
    given = raw.get(name, {})
    if not isinstance(given, dict):
        raise ConfigError(f"{CONFIG_PATH.as_posix()}: '{name}' must be an object")
    unknown = sorted(set(given) - set(DEFAULTS[name]))
    if unknown:
        raise ConfigError(f"{CONFIG_PATH.as_posix()}: unknown key(s) in '{name}': {', '.join(unknown)}")
    return {**DEFAULTS[name], **given}


def _strings(name: str, value: object) -> None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{CONFIG_PATH.as_posix()}: '{name}' must be a list of strings")


def _relative(name: str, value: object) -> None:
    """Settings name places inside the repository, so nothing here can reach this machine's own files."""
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{CONFIG_PATH.as_posix()}: '{name}' must be a path")
    if value.startswith(("/", "~")) or ":" in value or "\\" in value or ".." in Path(value).parts:
        raise ConfigError(f"{CONFIG_PATH.as_posix()}: '{name}' must be a forward-slash path inside the repository, "
                          f"not '{value}'")
