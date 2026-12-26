import hashlib
import json
import os
import sys
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from showcase.agents import personal_voice, speech
from showcase.voice_capture.session import confirm_consent, new_session, read_consent
from tests.voice_capture.conftest import write_wav

ROWS = [{"text": "Welcome."}, {"text": "Let's build it."}]


@pytest.fixture
def configured(tmp_path, monkeypatch):
    session = new_session(tmp_path, "Example speaker", minutes=1)
    take = write_wav(session / "takes" / "line1.wav", rate=16000)
    confirm_consent(session, take)
    model = tmp_path / "model"
    model.mkdir()
    for filename in ("config.json", "model.pth", "vocab.json"):
        (model / filename).write_bytes(b"stub")
    monkeypatch.setenv("SHOWCASE_VOICE_SESSION", str(session))
    monkeypatch.setenv("SHOWCASE_XTTS_MODEL", str(model))
    monkeypatch.setattr(personal_voice, "find_spec", lambda name: object())
    return session, take, model


def test_standard_modes_never_access_a_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(personal_voice, "verified_inputs", lambda: pytest.fail("read recording"))
    monkeypatch.setattr(speech.shutil, "which", lambda name: None)
    speech.synthesize(ROWS, tmp_path, "silent")
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match="espeak-ng"):
        speech.validate_voice("espeak-ng")
    with pytest.raises(ValueError, match="Unknown"):
        speech.synthesize(ROWS, tmp_path, "typo")
    monkeypatch.setattr(speech.shutil, "which", lambda name: name)
    spoken = []
    monkeypatch.setattr(speech, "speak", lambda text, path: spoken.append((text, path.name)))
    speech.synthesize(ROWS, tmp_path, "espeak-ng")
    assert spoken == [("Welcome.", "1.wav"), ("Let's build it.", "2.wav")]


@pytest.mark.parametrize("custom", [False, True])
def test_portable_espeak_receives_data_path_without_changing_parent(tmp_path, monkeypatch, custom):
    binary = tmp_path / "Portable speech" / "espeak-ng.exe"
    (binary.parent / "espeak-ng-data").mkdir(parents=True)
    monkeypatch.setattr(speech.shutil, "which", lambda name: str(binary))
    monkeypatch.delenv("ESPEAK_DATA_PATH", raising=False)
    if custom:
        monkeypatch.setenv("ESPEAK_DATA_PATH", str(tmp_path))
    run = Mock()
    monkeypatch.setattr(speech.subprocess, "run", run)
    target = write_wav(tmp_path / "spoken.wav", seconds=1, rate=16000)
    assert speech.speak("100% local", target) == 1
    args, options = run.call_args
    assert args[0][0] == str(binary)
    assert options["cwd"] == target.parent
    assert args[0][args[0].index("-w") + 1] == target.name
    assert options["input"] == b"100% local"
    assert options["env"]["ESPEAK_DATA_PATH"] == str(tmp_path if custom else binary.parent)
    assert os.environ.get("ESPEAK_DATA_PATH") == (str(tmp_path) if custom else None)


def test_xtts_requires_explicit_session_with_confirmed_consent(tmp_path, monkeypatch):
    monkeypatch.delenv("SHOWCASE_VOICE_SESSION", raising=False)
    with pytest.raises(ValueError, match="SHOWCASE_VOICE_SESSION"):
        speech.validate_voice("xtts")
    session = new_session(tmp_path, "Example speaker", minutes=1)
    monkeypatch.setenv("SHOWCASE_VOICE_SESSION", str(session))
    with pytest.raises(ValueError, match="consent"):
        speech.validate_voice("xtts")


def test_xtts_rechecks_take_at_synthesis(configured, tmp_path, monkeypatch):
    _, take, _ = configured
    monkeypatch.setattr(personal_voice, "_load_model", lambda path: pytest.fail("loaded model"))
    speech.validate_voice("xtts")
    take.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="consent"):
        speech.synthesize(ROWS, tmp_path, "xtts")
    assert not list(tmp_path.glob("*.wav"))


@pytest.mark.parametrize(
    "change", ["outside", "pending", "corrupt", "bad_audio", "missing_stamp", "wrong_text"]
)
def test_xtts_rejects_bad_inputs_before_loading_model(configured, tmp_path, monkeypatch, change):
    session, take, _ = configured
    record = read_consent(session)
    if change == "outside":
        take.rename(tmp_path / "outside.wav")
        record["take"] = "../outside.wav"
    elif change == "pending":
        record["status"] = "pending"
    elif change == "missing_stamp":
        record.pop("confirmed_at")
    elif change == "wrong_text":
        record["consent_text"] = ""
    elif change == "bad_audio":
        take.write_bytes(b"not a wave")
        record["sha256"] = hashlib.sha256(take.read_bytes()).hexdigest()
    else:
        record = None
    (session / "consent.json").write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(personal_voice, "_load_model", lambda path: pytest.fail("loaded model"))
    with pytest.raises(ValueError, match="consent"):
        speech.synthesize(ROWS, tmp_path, "xtts")


def test_xtts_does_not_fetch_missing_dependencies_or_weights(configured, monkeypatch):
    _, _, model = configured
    monkeypatch.setattr(personal_voice, "find_spec", lambda name: None)
    with pytest.raises(ValueError, match="voice-clone"):
        speech.validate_voice("xtts")
    (model / "model.pth").unlink()
    with pytest.raises(ValueError, match="model.pth"):
        speech.validate_voice("xtts")


@pytest.mark.parametrize("device", ["cuda", "cpu"])
def test_xtts_loads_only_local_checkpoint(configured, monkeypatch, device):
    _, _, directory = configured
    config = Mock()
    model = Mock()
    factory = Mock(return_value=model)
    modules = {
        "torch": SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: device == "cuda")),
        "TTS.tts.configs.xtts_config": SimpleNamespace(XttsConfig=lambda: config),
        "TTS.tts.models.xtts": SimpleNamespace(Xtts=factory),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    assert personal_voice._load_model(directory) is model.to.return_value
    config.load_json.assert_called_once_with(str(directory / "config.json"))
    factory.assert_called_once_with(config)
    model.load_checkpoint.assert_called_once_with(config, checkpoint_dir=str(directory), eval=True)
    model.to.assert_called_once_with(device)


def test_xtts_reference_deleted_on_model_failure(configured, tmp_path, monkeypatch):
    model = Mock()
    model.get_conditioning_latents.side_effect = RuntimeError("model error")
    monkeypatch.setattr(personal_voice, "_load_model", lambda path: model)
    with pytest.raises(ValueError, match="local model"):
        speech.synthesize(ROWS, tmp_path, "xtts")
    reference = Path(model.get_conditioning_latents.call_args.kwargs["audio_path"][0])
    assert not reference.exists()
    assert not list(tmp_path.glob("*.wav"))


def test_xtts_shares_one_verified_reference_across_shots(configured, tmp_path, monkeypatch):
    _, take, directory = configured
    approved = take.read_bytes()
    output = tmp_path / "output"
    output.mkdir()
    model = Mock()
    references = []

    def condition(audio_path):
        reference = Path(audio_path[0])
        assert reference != take and reference.read_bytes() == approved
        references.append(reference)
        return "conditioning", "speaker"

    model.get_conditioning_latents.side_effect = condition
    model.inference.return_value = {"wav": [0.1, 0.0, -0.1] * 8000}
    loader = Mock(return_value=model)
    monkeypatch.setattr(personal_voice, "_load_model", loader)
    speech.synthesize(ROWS, output, "xtts")
    loader.assert_called_once_with(directory)
    assert len(references) == 1 and not references[0].exists()
    assert sorted(f.name for f in output.iterdir()) == ["1.wav", "2.wav"]
    for number, row in enumerate(ROWS, 1):
        call = model.inference.call_args_list[number - 1]
        assert call.args == (row["text"], "en", "conditioning", "speaker")
        assert call.kwargs == {"enable_text_splitting": True}
        with wave.open(str(output / f"{number}.wav")) as audio:
            assert audio.getnchannels() == 1 and audio.getsampwidth() == 2
            assert audio.getframerate() == audio.getnframes() == 24000


def test_xtts_rejects_empty_output(configured, tmp_path, monkeypatch):
    model = Mock()
    model.get_conditioning_latents.return_value = ("conditioning", "speaker")
    model.inference.return_value = {"wav": [0.0] * 20}
    monkeypatch.setattr(personal_voice, "_load_model", lambda path: model)
    with pytest.raises(ValueError, match="shot 1"):
        speech.synthesize(ROWS, tmp_path, "xtts")
    assert not (tmp_path / "1.wav").exists()


@pytest.mark.skipif(os.getenv("SHOWCASE_TEST_XTTS") != "1", reason="opt-in local XTTS smoke test")
def test_real_xtts(tmp_path):
    speech.synthesize([{"text": "Welcome to Showcase Studio."}], tmp_path, "xtts")
    with wave.open(str(tmp_path / "1.wav")) as audio:
        assert audio.getnframes() > 0 and audio.getframerate() == 24000
