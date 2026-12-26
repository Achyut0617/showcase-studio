import pytest

_LLM_SETTINGS = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "SHOWCASE_LLM_PROVIDER", "SHOWCASE_LLM_MODEL",
                 "SHOWCASE_LLM_PRICE_IN", "SHOWCASE_LLM_PRICE_OUT")


@pytest.fixture(autouse=True)
def _no_real_llm(monkeypatch):
    """Tests never reach a real model: ignore the developer's .env and LLM variables."""
    for name in (*_LLM_SETTINGS, "SHOWCASE_STYLE_REFERENCE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("showcase.cli.load_env_file", lambda *a, **k: [])


@pytest.fixture
def sample_source(tmp_path):
    """A tiny local project named like the real NearbyConnect, so tests stay offline."""
    root = tmp_path / "src" / "NearbyConnect"
    (root / "app").mkdir(parents=True)
    (root / "app" / "main.py").write_text("print('hello')\n", encoding="utf-8")
    (root / "README.md").write_text("# NearbyConnect\n", encoding="utf-8")
    return str(root)


@pytest.fixture
def fake_media(monkeypatch):
    """Only replace external speech and FFmpeg calls for orchestration tests."""
    from showcase.agents import export, production

    def synthesize(rows, folder, voice):
        if voice != "silent":
            for i in range(1, len(rows) + 1):
                (folder / f"{i}.wav").write_bytes(b"test speech")

    def encode(root, work, rows, silent, *, audio_dir):
        if not silent:
            assert (audio_dir / "1.wav").read_bytes() == b"test speech"
        (work / "showcase.mp4").write_bytes(b"test movie")

    monkeypatch.setattr(production, "synthesize", synthesize)
    monkeypatch.setattr(export, "preview_prerequisites", lambda *a, **kw: None)
    monkeypatch.setattr(export, "encode", encode)
    monkeypatch.setattr(export, "inspect_video", lambda *a: {})
    monkeypatch.setattr(production, "inspect_video", lambda *a: {})
    monkeypatch.setattr(production, "_decode", lambda *a: None)
