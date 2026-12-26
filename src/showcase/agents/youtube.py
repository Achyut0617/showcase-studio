"""Optional YouTube Data API client. The caller verifies approval before upload."""

import re
from pathlib import Path

UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


class UploadUnconfirmed(ValueError):
    """The upload may have reached YouTube. Check the channel before retrying."""


def upload_private(movie: Path, title: str, description: str, token_file: Path) -> str:
    """Upload an approved MP4 and return its private YouTube video ID."""
    if not title.strip() or len(title) > 100 or re.search("[<>]", title):
        raise ValueError("YouTube needs a title of 1–100 characters without angle brackets")
    if len(description) > 5000 or re.search("[<>]", description):
        raise ValueError("YouTube needs a description of at most 5000 characters without <>")
    if movie.is_symlink() or not movie.is_file() or not movie.stat().st_size:
        raise ValueError("Expected a non-empty video file")
    if not token_file.is_file():
        raise ValueError("Provide a Google authorized-user JSON token file. See docs/youtube.md")

    # Local exports and approval never require Google packages or credentials.
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseUpload
    except ImportError:
        raise ValueError('Install YouTube support with pip install -e ".[youtube]"') from None

    try:
        credentials = Credentials.from_authorized_user_file(str(token_file), scopes=[UPLOAD_SCOPE])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("Invalid YouTube OAuth token file. See docs/youtube.md") from None

    body = {
        "snippet": {"title": title, "description": description},
        "status": {"privacyStatus": "private"},
    }
    with movie.open("rb") as stream:
        try:
            client = build("youtube", "v3", credentials=credentials, cache_discovery=False)
        except Exception:
            raise ValueError("Could not initialize the YouTube API client") from None
        try:
            with client:
                media = MediaIoBaseUpload(
                    stream, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True,
                )
                request = client.videos().insert(
                    part="snippet,status", body=body, media_body=media, notifySubscribers=False,
                )
                response = None
                while response is None:
                    _, response = request.next_chunk(num_retries=3)
        except Exception as exc:
            # Google errors can contain the resumable session URI or OAuth token details.
            status = getattr(getattr(exc, "resp", None), "status", None)
            code = f" (HTTP {status})" if type(status) is int else ""
            raise UploadUnconfirmed(
                f"YouTube upload failed{code}. Check YouTube Studio before retrying."
            ) from None

    video_id = response.get("id") if isinstance(response, dict) else None
    status = response.get("status") if isinstance(response, dict) else None
    if (not isinstance(video_id, str) or not re.fullmatch(r"[\w-]+", video_id, re.ASCII)
            or not isinstance(status, dict) or status.get("privacyStatus") != "private"
            or status.get("uploadStatus") in ("failed", "rejected", "deleted")):
        raise UploadUnconfirmed("Private upload unconfirmed. Check YouTube Studio before retrying.")
    return video_id
