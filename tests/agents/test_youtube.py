"""The upload boundary must remain private even if the optional client is unavailable."""

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, call

import pytest

from showcase.agents.youtube import UPLOAD_SCOPE, UploadUnconfirmed, upload_private


@pytest.fixture
def files(tmp_path):
    token = tmp_path / "token.json"
    token.write_text("{}", encoding="utf-8")
    movie = tmp_path / "showcase.mp4"
    movie.write_bytes(b"video")
    return movie, token


@pytest.fixture
def google(monkeypatch):
    credentials = MagicMock()
    build = MagicMock()
    media = MagicMock()
    monkeypatch.setitem(sys.modules, "google.oauth2.credentials",
                        SimpleNamespace(Credentials=credentials))
    monkeypatch.setitem(sys.modules, "googleapiclient.discovery", SimpleNamespace(build=build))
    monkeypatch.setitem(sys.modules, "googleapiclient.http",
                        SimpleNamespace(MediaIoBaseUpload=media))
    insert = build.return_value.videos.return_value.insert
    return SimpleNamespace(load=credentials.from_authorized_user_file, build=build, media=media,
                           insert=insert, chunk=insert.return_value.next_chunk)


def test_only_uploads_private_with_no_notifications(google, files):
    movie, token = files
    result = {"id": "a1_2-b3XY8z", "status": {"privacyStatus": "private"}}
    google.chunk.side_effect = [(object(), None), (None, result)]
    assert upload_private(movie, "Demo", "Description", token) == result["id"]
    google.load.assert_called_once_with(str(token), scopes=[UPLOAD_SCOPE])
    google.build.assert_called_once_with(
        "youtube", "v3", credentials=google.load.return_value, cache_discovery=False,
    )
    stream, = google.media.call_args.args
    assert stream.name == str(movie) and stream.closed
    assert google.media.call_args.kwargs["resumable"]
    assert google.media.call_args.kwargs["mimetype"] == "video/mp4"
    google.insert.assert_called_once_with(
        part="snippet,status", notifySubscribers=False, media_body=google.media.return_value,
        body={"snippet": {"title": "Demo", "description": "Description"},
              "status": {"privacyStatus": "private"}},
    )
    assert google.chunk.call_args_list == [call(num_retries=3)] * 2


@pytest.mark.parametrize("response", [
    {}, [], {"id": "valid"}, {"id": "../bad", "status": {"privacyStatus": "private"}},
    {"id": "valid", "status": {"privacyStatus": "public"}},
    {"id": "valid", "status": {"privacyStatus": "private", "uploadStatus": "rejected"}},
])
def test_requires_confirmation(google, files, response):
    movie, token = files
    google.chunk.return_value = (None, response)
    with pytest.raises(UploadUnconfirmed, match="YouTube Studio"):
        upload_private(movie, "Demo", "", token)


def test_api_error_is_redacted_and_warns_of_possible_duplicate(google, files):
    movie, token = files
    error = RuntimeError("token=secret")
    error.resp = SimpleNamespace(status=403)
    google.chunk.side_effect = error
    with pytest.raises(UploadUnconfirmed, match="HTTP 403") as exc:
        upload_private(movie, "Demo", "", token)
    assert "secret" not in str(exc.value)
    google.insert.assert_called_once()


def test_invalid_token_is_a_redacted_preflight_error(google, files):
    movie, token = files
    google.load.side_effect = ValueError("token=secret")
    with pytest.raises(ValueError, match="OAuth token") as exc:
        upload_private(movie, "Demo", "", token)
    assert not isinstance(exc.value, UploadUnconfirmed)
    assert "secret" not in str(exc.value)
    google.build.assert_not_called()


@pytest.mark.parametrize(("title", "description"), [
    ("   ", ""), ("x" * 101, ""), ("<demo>", ""), ("Demo", ">"), ("Demo", "x" * 5001),
])
def test_bad_metadata_stops_before_auth(google, files, title, description):
    movie, token = files
    with pytest.raises(ValueError):
        upload_private(movie, title, description, token)
    google.load.assert_not_called()


def test_missing_optional_packages(monkeypatch, files):
    movie, token = files
    monkeypatch.setitem(sys.modules, "googleapiclient.discovery", None)
    with pytest.raises(ValueError, match="youtube"):
        upload_private(movie, "Demo", "", token)


def test_missing_files_stop_before_auth(google, files):
    movie, token = files
    missing = movie.parent / "absent"
    with pytest.raises(ValueError, match="token file"):
        upload_private(movie, "Demo", "", missing)
    movie.write_bytes(b"")
    with pytest.raises(ValueError, match="non-empty"):
        upload_private(movie, "Demo", "", token)
    google.load.assert_not_called()
