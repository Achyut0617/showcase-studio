# Private YouTube upload

The standard pipeline stops for review and then builds a local ZIP on approval
and resume. Only `showcase upload-youtube` sends the full walkthrough MP4,
a project title and a short description to YouTube. The client requests
[private visibility and no subscriber notifications](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert).
The highlight, subtitles, repository and voice samples stay local.

## Set up the channel

1. In [Google Cloud](https://console.cloud.google.com/), enable the YouTube Data
   API v3, configure the OAuth consent screen and, if the app is in testing, add
   your account as a test user. Create an [OAuth desktop client](https://developers.google.com/identity/protocols/oauth2/native-app).
2. Save its downloaded JSON as `client.json` in a private directory outside
   the checkout and job folders. Restrict that directory to your user account.
3. From the Studio checkout, install the optional client in your active environment.

```bash
python -m pip install -e ".[youtube]"
```

Run this Python snippet from the private directory. It opens a browser for
[YouTube upload authorization](https://developers.google.com/youtube/data/guides/uploading_a_video).
Select the channel that should receive the walkthrough. Keep both files private.
The generated `token.json` grants upload access.

```python
import os
from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(
    "client.json",
    scopes=["https://www.googleapis.com/auth/youtube.upload"],
    autogenerate_code_verifier=True,
)
credentials = flow.run_local_server(host="127.0.0.1", port=0, prompt="consent")
fd = os.open("token.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as out:
    out.write(credentials.to_json())
```

## Review and upload

Replace `JOB` with the job folder printed by Studio. Check the video and
transcript for sensitive material, including terminal output and code. If
you've already approved and packaged the reviewed version, use only the last
command. Supply the path to the generated authorized-user file.

```bash
showcase approve JOB --by "Your Name"
showcase resume JOB
showcase verify-release JOB
showcase upload-youtube JOB --token-file "/path/to/private/token.json"
```

A confirmed upload prints the video ID and records it in
`JOB/publish/youtube-<mp4-sha256>.json`. Check processing, captions and
visibility in [YouTube Studio](https://studio.youtube.com/) before sharing.

A connection failure can leave a `pending` receipt even when YouTube received
the video. That receipt blocks duplicate attempts for the same MP4 in this
job. Check the channel first. Only if you have confirmed that the upload is
absent, move the pending receipt aside and retry. If access was revoked,
move the old token aside and repeat authorization.
