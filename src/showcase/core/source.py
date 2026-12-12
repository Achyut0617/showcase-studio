"""Turn a project source (GitHub URL, SSH remote or local folder) into a project name."""

import re
from pathlib import Path

# A repo page link copied from the browser: .../repo/tree/<branch>[/path] or /blob/...
# (GitLab adds "/-" before tree/blob).
_BROWSER_PATH = re.compile(r"^(https://[^/]+/.+?)(?:/-)?/(?:tree|blob)/([^/?#]+)")


def split_browser_url(source: str) -> tuple[str, str | None]:
    """Return ``(repo_url, branch)`` for a link to a branch or file page, else ``(source, None)``.

    ``https://github.com/u/repo/tree/dev/src`` -> ``("https://github.com/u/repo", "dev")``.
    A branch name holding ``/`` cannot be told apart from a folder here, so only
    its first part is taken.
    """
    text = source.strip()
    m = _BROWSER_PATH.match(text)
    if not m:
        return text, None
    return m.group(1), m.group(2)


def project_name_from_source(source: str) -> str:
    """Return a lowercase slug ``[a-z0-9-]`` naming the project at ``source``.

    Accepts https URLs (also a branch or file page link copied from the browser),
    ``git@host:user/repo.git`` remotes and local paths
    (POSIX or Windows). Local paths ending in ``.`` or ``..`` are named after the
    folder they point to, so ``showcase run .`` works.
    Raises ``ValueError`` when no usable name remains.
    """
    text = re.split(r"[?#]", split_browser_url(source)[0], maxsplit=1)[0]  # drop ?query, #frag
    if "://" not in text and not text.startswith("git@"):
        parts = [p for p in re.split(r"[/\\]", text) if p]
        if parts and parts[-1] in (".", ".."):
            text = Path(text).expanduser().resolve().name
    parts = [p for p in re.split(r"[/\\:]", text) if p]
    if not parts:
        raise ValueError(f"cannot name a project from source {source!r}")
    last = parts[-1]
    if last.lower().endswith(".git"):
        last = last[:-4]
    slug = re.sub(r"[^a-z0-9]+", "-", last.lower()).strip("-")
    if not slug:
        raise ValueError(f"cannot name a project from source {source!r}")
    return slug
