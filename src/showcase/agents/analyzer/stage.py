"""The analyze stage: fetch the project, map it, and describe it.

T1.2 writes ingest.json (files, languages, manifests, sensitive files).
T1.3 writes code_map.json (symbols, dependency graph, call graph, entry points).
T1.4 turns these into brief.json / brief.md with an LLM.
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime
from pathlib import Path

from showcase.agents.analyzer.brief import BRIEF_JSON, BRIEF_MD, generate_brief
from showcase.agents.analyzer.codemap import build_code_map
from showcase.agents.analyzer.ingest import fetch_source, scan_tree
from showcase.core.job import Job
from showcase.core.llm import LLMClient, UsageLog

INGEST_FILE = "ingest.json"
CODE_MAP_FILE = "code_map.json"


def _archive_previous_brief(folder: Path) -> None:
    """Keep hand edits for comparison, but never reuse them for a new source scan."""
    previous = [folder / name for name in (BRIEF_JSON, BRIEF_MD)]
    files = [path for path in previous if path.is_file() or path.is_symlink()]
    if files:
        backup = Path(tempfile.mkdtemp(prefix="previous-brief-", dir=folder))
        for path in files:
            path.rename(backup / path.name)


class AnalyzeStage:
    name = "analyze"

    def __init__(
        self,
        fetch=fetch_source,
        max_file_bytes: int = 1_000_000,
        llm: LLMClient | None = None,
        budget_usd: float = 1.0,
    ) -> None:
        self._fetch = fetch
        self._max_file_bytes = max_file_bytes
        self._llm = llm  # None when no API key is set: brief is skipped
        self._budget_usd = budget_usd

    def run(self, job: Job) -> None:
        repo = job.path / "input" / "repo"
        fetched = self._fetch(job.source, repo)
        scan = scan_tree(repo, max_file_bytes=self._max_file_bytes)
        record = {
            "source": job.source,
            "fetched": fetched,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
            "repo_dir": "input/repo",
            **scan,
        }
        _archive_previous_brief(job.path)
        (job.path / INGEST_FILE).write_text(json.dumps(record, indent=2), encoding="utf-8")
        code_map = build_code_map(repo, scan)
        (job.path / CODE_MAP_FILE).write_text(json.dumps(code_map, indent=2), encoding="utf-8")
        summary = code_map["summary"]

        langs = ", ".join(
            f"{name} {info['lines']}" for name, info in list(scan["languages"].items())[:5]
        )
        lines = [
            f"analyze: ingested {job.source} ({fetched.get('commit') or fetched['kind']})",
            f"files: {scan['totals']['files']}, code lines: {scan['totals']['code_lines']}",
            f"primary language: {scan['primary_language']}",
            f"languages (lines): {langs or 'none'}",
            f"manifests: {', '.join(scan['manifests']) or 'none'}",
            f"code map: {summary['modules']} modules, {summary['symbols']} symbols, "
            f"{summary['dependency_edges']} internal imports, {len(code_map['calls'])} calls",
            "entry points: "
            + (", ".join(e["path"] for e in summary["entry_points"]) or "none found"),
        ]
        if code_map["parse_errors"]:
            lines.append(f"could not parse: {', '.join(code_map['parse_errors'])}")
        if scan["sensitive_files"]:
            lines.append(
                f"sensitive files (contents never sent to an LLM): "
                f"{', '.join(scan['sensitive_files'])}"
            )
        log = job.path / "logs" / f"{self.name}.log"
        if self._llm is None:
            lines.append("brief: skipped - no LLM configured "
                         "(set GEMINI_API_KEY or SHOWCASE_LLM_PROVIDER=ollama in .env)")
        else:
            usage = UsageLog.for_job(job.path, self._budget_usd)
            try:
                brief = generate_brief(job.path, repo, record, code_map, self._llm, usage)
            except Exception as exc:
                # Record the failing step without logging the prompt or raw provider reply.
                lines.append(f"brief: failed with {type(exc).__name__}. See showcase status.")
                log.write_text("\n".join(lines) + "\n", "utf-8")
                raise
            lines.append(f"brief: written by {brief['model']}, spent ${usage.spent_usd:.4f}")
            if brief["unverified_paths"]:
                dropped = ", ".join(brief["unverified_paths"])
                lines.append(f"brief: dropped made-up paths: {dropped}")
        log.write_text("\n".join(lines) + "\n", "utf-8")
