import os
import subprocess

import pytest

from showcase.agents.analyzer.ingest import (
    IngestError,
    detect_language,
    fetch_source,
    is_remote,
    scan_tree,
)


def write(root, rel, text="", data=None):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if data is not None:
        p.write_bytes(data)
    else:
        p.write_text(text, encoding="utf-8")
    return p


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root, "app/main.py", "import os\n\nprint('hi')\n")
    write(root, "app/util.py", "def f():\n    return 1\n")
    write(root, "web/App.tsx", "export const A = () => null;\n")
    write(root, "README.md", "# Proj\n")
    write(root, "package.json", "{}\n")
    write(root, "pyproject.toml", "[project]\nname='p'\n")
    write(root, "Dockerfile", "FROM python:3.12\n")
    write(root, ".env", "API_KEY=secret\n")
    write(root, ".env.example", "API_KEY=\n")
    write(root, "logo.png", data=b"\x89PNG\r\n\x1a\n\x00\x00\x00")
    write(root, "node_modules/lib/index.js", "module.exports = 1\n")
    write(root, ".git/HEAD", "ref: refs/heads/main\n")
    return root


# --- language detection ---------------------------------------------------


@pytest.mark.parametrize(
    "name,lang",
    [
        ("a.py", "Python"),
        ("a.tsx", "TypeScript"),
        ("a.jsx", "JavaScript"),
        ("a.mts", "TypeScript"),
        ("a.cts", "TypeScript"),
        ("a.c", "C"),
        ("a.h", "C"),
        ("a.cpp", "C++"),
        ("Dockerfile", "Dockerfile"),
        ("Makefile", "Makefile"),
        ("CMakeLists.txt", "CMake"),
        ("README.md", "Markdown"),
        ("package-lock.json", "Lockfile"),
        ("data.weird", None),
    ],
)
def test_detect_language_by_name(tmp_path, name, lang):
    p = write(tmp_path, name, "x\n")
    assert detect_language(p) == lang


def test_detect_language_from_shebang(tmp_path):
    p = write(tmp_path, "bin/run", "#!/usr/bin/env python3\nprint(1)\n")
    assert detect_language(p) == "Python"
    q = write(tmp_path, "bin/go", "#!/bin/bash\necho hi\n")
    assert detect_language(q) == "Shell"


@pytest.mark.parametrize("line, lang", [
    ("#!/usr/bin/env -S deno run --allow-net", "TypeScript"),
    ("#!/usr/bin/env bun", "JavaScript"),
    ("#!/usr/bin/env tsx", "TypeScript"),
    ("#!/usr/bin/env Rscript", "R"),
    ("#!/usr/bin/env pwsh", "PowerShell"),
    ("#!/usr/bin/fish", "Shell"),
])
def test_detect_language_from_newer_runtime_shebangs(tmp_path, line, lang):
    p = write(tmp_path, "bin/tool", f"{line}\nmain()\n")
    assert detect_language(p) == lang


# --- tree scan ------------------------------------------------------------


def test_scan_counts_languages_and_picks_primary(project):
    result = scan_tree(project)
    langs = result["languages"]
    assert langs["Python"] == {"files": 2, "lines": 5, "kind": "code"}
    assert langs["TypeScript"]["files"] == 1
    assert result["primary_language"] == "Python"  # Markdown/TOML never win


def test_scan_skips_vendor_and_git_dirs(project):
    paths = {f["path"] for f in scan_tree(project)["files"]}
    assert "app/main.py" in paths
    assert not any(p.startswith(("node_modules/", ".git/")) for p in paths)
    assert set(scan_tree(project)["skipped_dirs"]) >= {"node_modules", ".git"}


def test_scan_uses_posix_relative_paths(project):
    for f in scan_tree(project)["files"]:
        assert "\\" not in f["path"] and not f["path"].startswith("/")


def test_binary_files_are_flagged_and_not_line_counted(project):
    files = {f["path"]: f for f in scan_tree(project)["files"]}
    assert files["logo.png"]["binary"] is True
    assert files["logo.png"]["lines"] is None


def test_secret_files_flagged_but_examples_are_not(project):
    files = {f["path"]: f for f in scan_tree(project)["files"]}
    assert files[".env"]["sensitive"] is True
    assert files[".env.example"]["sensitive"] is False
    assert ".env" in scan_tree(project)["sensitive_files"]


def test_manifests_found(project):
    assert set(scan_tree(project)["manifests"]) == {"package.json", "pyproject.toml", "Dockerfile"}


def test_large_files_not_line_counted(project):
    write(project, "big.py", "x = 1\n" * 50)
    files = {f["path"]: f for f in scan_tree(project, max_file_bytes=100)["files"]}
    assert files["big.py"]["lines"] is None
    assert files["big.py"]["skipped"] == "too_large"


@pytest.mark.skipif(os.name == "nt", reason="symlinks need admin on Windows")
def test_symlinks_are_never_followed(project, tmp_path):
    outside = write(tmp_path, "outside/secret.txt", "top secret\n")
    (project / "link.txt").symlink_to(outside)
    (project / "linkdir").symlink_to(outside.parent, target_is_directory=True)
    files = {f["path"]: f for f in scan_tree(project)["files"]}
    assert files["link.txt"]["skipped"] == "symlink"
    assert files["link.txt"]["lines"] is None
    assert not any(p.startswith("linkdir/") for p in files)


def test_totals(project):
    totals = scan_tree(project)["totals"]
    assert totals["files"] == len(scan_tree(project)["files"])
    assert totals["code_lines"] == 6  # 5 Python + 1 TypeScript


# --- source fetching ------------------------------------------------------


@pytest.mark.parametrize(
    "src,remote",
    [
        ("https://github.com/Achyut0617/NearbyConnect", True),
        ("git@github.com:Achyut0617/NearbyConnect.git", True),
        ("ssh://git@github.com/a/b.git", True),
        ("/home/me/project", False),
        ("C:\\code\\proj", False),
    ],
)
def test_is_remote(src, remote):
    assert is_remote(src) is remote


@pytest.mark.parametrize(
    "src",
    [
        "ext::sh -c touch% /tmp/pwned",  # git's ext transport runs commands
        "--upload-pack=touch /tmp/pwned",
        "file:///etc",
        "http://github.com/a/b",  # plain http not allowed
    ],
)
def test_fetch_rejects_unsafe_sources(tmp_path, src):
    with pytest.raises(IngestError):
        fetch_source(src, tmp_path / "repo")


def test_fetch_missing_local_folder_raises(tmp_path):
    with pytest.raises(IngestError, match="not found"):
        fetch_source(str(tmp_path / "nope"), tmp_path / "repo")


def test_fetch_local_copies_without_vendor_dirs(project, tmp_path):
    dest = tmp_path / "job" / "repo"
    info = fetch_source(str(project), dest)
    assert (dest / "app" / "main.py").exists()
    assert not (dest / "node_modules").exists()
    assert info["kind"] == "local"


def test_fetch_remote_builds_safe_git_command(tmp_path):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        if "clone" in args:
            (tmp_path / "repo").mkdir()
            return subprocess.CompletedProcess(args, 0, "", "")
        return subprocess.CompletedProcess(args, 0, "abc123\n", "")

    info = fetch_source("https://github.com/a/b", tmp_path / "repo", runner=fake_run)
    clone_args, kwargs = calls[0]
    assert clone_args[0] == "git" and "clone" in clone_args
    assert "--depth" in clone_args
    assert "protocol.allow=never" in clone_args  # blocks ext::, file:// etc. even if parsed
    i = clone_args.index("--")
    assert clone_args[i + 1 :] == ["https://github.com/a/b", str(tmp_path / "repo")]
    assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert kwargs.get("shell") in (None, False)
    assert info == {"kind": "git", "commit": "abc123"}


def test_fetch_branch_page_link_clones_that_branch(tmp_path):
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        if "clone" in args:
            (tmp_path / "repo").mkdir()
        return subprocess.CompletedProcess(args, 0, "abc123\n", "")

    link = "https://github.com/a/b/tree/dev/src"
    info = fetch_source(link, tmp_path / "repo", runner=fake_run)
    clone_args = calls[0]
    i = clone_args.index("--")
    assert clone_args[i + 1] == "https://github.com/a/b"
    assert clone_args[clone_args.index("--branch") + 1] == "dev"
    assert info == {"kind": "git", "commit": "abc123", "branch": "dev"}


def test_fetch_odd_branch_name_in_a_link_is_refused(tmp_path):
    with pytest.raises(IngestError, match="branch"):
        fetch_source("https://github.com/a/b/tree/-x", tmp_path / "repo",
                     runner=lambda *a, **k: None)


def test_fetch_remote_failure_raises_with_git_message(tmp_path):
    def fake_run(args, **kwargs):
        return subprocess.CompletedProcess(args, 128, "", "fatal: repository not found\n")

    with pytest.raises(IngestError, match="repository not found"):
        fetch_source("https://github.com/a/missing", tmp_path / "repo", runner=fake_run)


def test_fetch_replaces_leftover_folder_from_crashed_run(project, tmp_path):
    dest = tmp_path / "repo"
    write(dest, "stale.txt", "old\n")
    fetch_source(str(project), dest)
    assert not (dest / "stale.txt").exists()


def test_lock_files_are_generated_not_data(project):
    write(project, "package-lock.json", "{\n}\n" * 500)
    langs = scan_tree(project)["languages"]
    assert langs["Lockfile"]["kind"] == "generated"
    assert "JSON" not in langs or langs["JSON"]["lines"] < 10


@pytest.mark.parametrize(
    "lock", ["bun.lock", "pdm.lock", "flake.lock", "pubspec.lock", "Podfile.lock",
             "packages.lock.json"],
)
def test_more_lock_files_are_generated(project, lock):
    write(project, lock, "x\n" * 200)
    scan = scan_tree(project)
    entry = next(f for f in scan["files"] if f["path"] == lock)
    assert entry["language"] == "Lockfile"
    assert scan["languages"]["Lockfile"]["kind"] == "generated"


def test_slow_rev_parse_does_not_fail_a_good_clone(tmp_path):
    def fake_run(args, **kwargs):
        if "clone" in args:
            (tmp_path / "repo").mkdir()
            return subprocess.CompletedProcess(args, 0, "", "")
        raise subprocess.TimeoutExpired(args, kwargs.get("timeout", 60))

    info = fetch_source("https://github.com/a/b", tmp_path / "repo", runner=fake_run)
    assert info == {"kind": "git", "commit": None}


@pytest.mark.parametrize(
    "cache_dir",
    [".svelte-kit", ".turbo", ".angular", ".parcel-cache", ".expo", ".cache",
     ".ipynb_checkpoints", "htmlcov", ".hypothesis", ".docusaurus", "DerivedData"],
)
def test_framework_cache_dirs_are_skipped(project, cache_dir):
    write(project, f"{cache_dir}/output/bundle.js", "var x = 1;\n" * 1000)
    scan = scan_tree(project)
    assert not any(f["path"].startswith(cache_dir) for f in scan["files"])
    assert cache_dir in scan["skipped_dirs"]


@pytest.mark.parametrize(
    "name,lang",
    [
        ("model.jl", "Julia"), ("app.ex", "Elixir"), ("Main.hs", "Haskell"),
        ("core.clj", "Clojure"), ("main.zig", "Zig"), ("tool.pl", "Perl"),
        ("kernel.cu", "CUDA"), ("main.tf", "Terraform"), ("schema.graphql", "GraphQL"),
    ],
)
def test_detect_more_languages(tmp_path, name, lang):
    assert detect_language(write(tmp_path, name, "x\n")) == lang


def test_detect_php_and_lua_shebangs(tmp_path):
    assert detect_language(write(tmp_path, "tool", "#!/usr/bin/env php\n")) == "PHP"
    assert detect_language(write(tmp_path, "run", "#!/usr/bin/lua5.4\n")) == "Lua"


@pytest.mark.parametrize(
    "manifest",
    ["mix.exs", "Project.toml", "build.zig", "deno.json", "Package.swift", "app.cabal",
     "gem.gemspec"],
)
def test_more_ecosystem_manifests_found(project, manifest):
    write(project, manifest, "x\n")
    assert manifest in scan_tree(project)["manifests"]


@pytest.mark.parametrize(
    "name,sensitive",
    [
        (".git-credentials", True), (".htpasswd", True), ("secrets.yml", True),
        ("secret.json", True), ("prod.tfvars", True), ("terraform.tfstate", True),
        ("terraform.tfstate.backup", True), ("vault.kdbx", True), ("office.ovpn", True),
        ("kubeconfig", True), ("secrets.yml.example", False), ("secrets.py", False),
        ("server.ppk", True), ("AuthKey_ABC123.p8", True), (".pgpass", True),
        (".my.cnf", True), (".s3cfg", True), (".boto", True), ("my.cnf", False),
        ("credentials", True), (".vault-token", True), (".terraformrc", True),
        ("service.keytab", True), ("credentials.md", False), ("credentials.py", False),
    ],
)
def test_more_secret_files_flagged(project, name, sensitive):
    write(project, name, "x\n")
    assert (name in scan_tree(project)["sensitive_files"]) is sensitive


def test_compose_yml_counts_as_a_manifest():
    from showcase.agents.analyzer.ingest import MANIFESTS

    assert "compose.yml" in MANIFESTS


def test_local_job_inside_source_excludes_outputs_and_voice_recordings(project):
    job = project / "custom-jobs" / "job1"
    write(job, "job.json", "{}")
    write(project, "voice-samples/recording.wav", "private")
    write(project, "voice-dataset/manifest.csv", "private")
    dest = job / "input" / "repo"
    fetch_source(str(project), dest)
    assert (dest / "app/main.py").is_file()
    for name in ("custom-jobs", "voice-samples", "voice-dataset"):
        assert not (dest / name).exists()


def test_local_source_cannot_be_its_own_destination(project):
    with pytest.raises(IngestError, match="inside the job"):
        fetch_source(str(project), project)
    assert (project / "app/main.py").is_file()
