"""`showcase voice new | check | clean` - the command-line side of voice capture."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from showcase.voice_capture.clean import CleanError, clean_file
from showcase.voice_capture.export import export_dataset
from showcase.voice_capture.progress import format_progress, progress
from showcase.voice_capture.quality import (
    REDO,
    AudioError,
    audio_files,
    check_file,
    format_report,
    summarize,
    to_wav,
)
from showcase.voice_capture.script import CONSENT
from showcase.voice_capture.session import (
    ConsentError,
    confirm_consent,
    new_session,
    save_quality,
    session_of,
)
from showcase.voice_capture.split import clip_seconds, split_take


def _default_root() -> Path:
    return Path(os.environ.get("SHOWCASE_VOICE_DIR") or "voice-samples")


def add_parser(sub: argparse._SubParsersAction) -> None:
    voice = sub.add_parser("voice", help="record clean voice samples for the voice clone")
    vsub = voice.add_subparsers(dest="voice_command", required=True)

    new = vsub.add_parser("new", help="start a session: reading script + consent record")
    new.add_argument("--name", required=True, help="the speaker's name (goes in the consent line)")
    new.add_argument("--project", action="append", default=[], dest="projects",
                     help="a project to talk about (repeat for several)")
    new.add_argument("--minutes", type=float, default=10.0,
                     help="minutes of speech in this session (default 10)")
    new.add_argument("--part", type=int, default=1,
                     help="session number: 2, 3 ... continue with new lines (default 1)")
    new.add_argument("--lang", choices=sorted(CONSENT), default="en",
                     help="en (full), hi or mr (starter sets)")
    new.add_argument("--dir", type=Path, default=_default_root(),
                     help="where sessions go (default: $SHOWCASE_VOICE_DIR or ./voice-samples)")

    check = vsub.add_parser("check", help="say whether each take is good, usable or a re-take")
    check.add_argument("target", type=Path,
                       help="a recording (.wav, .m4a, .mp3, .opus ...) or a folder of them")
    check.add_argument("--json", action="store_true", help="print the results as JSON")
    check.add_argument("--redo-only", action="store_true",
                       help="list only the takes that need a re-take (totals still cover all)")

    split = vsub.add_parser("split", help="cut long takes into 3-15 s clips at natural pauses")
    split.add_argument("target", type=Path, help="a recording or a folder of them")
    split.add_argument("--min", type=float, default=3.0, help="shortest clip in seconds (3)")
    split.add_argument("--max", type=float, default=15.0, help="longest clip in seconds (15)")
    split.add_argument("--pause", type=float, default=0.25,
                       help="shortest silence to cut at, in seconds (0.25); raise it for "
                            "slow speakers or noisy rooms where short gaps are not real pauses")
    split.add_argument("--out", type=Path, help="output folder (default: <session>/clips)")

    export = vsub.add_parser("export", help="collect usable clips (consented sessions only)")
    export.add_argument("--out", type=Path, required=True, help="dataset folder to write")
    export.add_argument("--speaker", help="only this speaker's sessions")
    export.add_argument("--dir", type=Path, default=_default_root(),
                        help="sessions folder (default: $SHOWCASE_VOICE_DIR or ./voice-samples)")

    status = vsub.add_parser("status", help="usable minutes per speaker against the 30-minute goal")
    status.add_argument("--dir", type=Path, default=_default_root(),
                        help="sessions folder (default: $SHOWCASE_VOICE_DIR or ./voice-samples)")
    status.add_argument("--json", action="store_true", help="print the progress as JSON")

    consent = vsub.add_parser("consent", help="confirm the take where line 1 (consent) is read")
    consent.add_argument("take", type=Path, help="the recording that holds the consent line")

    clean = vsub.add_parser("clean", help="remove background noise (needs DeepFilterNet)")
    clean.add_argument("target", type=Path, help="a .wav file or a folder of them")
    clean.add_argument("--out", type=Path, help="output folder (default: <session>/clean)")


def run(args: argparse.Namespace) -> int:
    try:
        if args.voice_command == "new":
            folder = new_session(args.dir, args.name, args.projects, args.minutes, args.lang,
                                 part=args.part)
            print(f"session ready: {folder}")
            print(f"  1. read {folder / 'script.md'} - line 1 (your consent) comes first")
            print(f"  2. save each take as WAV in {folder / 'takes'}")
            print(f"  3. run: showcase voice check {folder / 'takes'}")
            print(f"  4. confirm consent: showcase voice consent {folder / 'takes'}/<first take>")
            return 0
        if args.voice_command == "check":
            return _check(args.target, as_json=args.json, redo_only=args.redo_only)
        if args.voice_command == "split":
            return _split(args.target, args.out, args.min, args.max, args.pause)
        if args.voice_command == "export":
            res = export_dataset(args.dir, args.out, args.speaker)
            print(f"{res.clips} clips, {res.seconds / 60:.1f} minutes -> {args.out}")
            summary = json.loads((args.out / "dataset.json").read_text(encoding="utf-8"))
            for name, minutes in summary["speakers"].items():
                print(f"  {name}: {minutes:.1f} minutes")
            for name in res.skipped_sessions:
                print(f"  skipped {name}: consent not confirmed (showcase voice consent <take>)")
            for name in res.rejected:
                print(f"  left out {name}: needs a re-take")
            return 0 if res.clips else 1
        if args.voice_command == "status":
            speakers = progress(args.dir)
            if args.json:
                print(json.dumps([s.to_dict() for s in speakers], indent=2, ensure_ascii=False))
            else:
                print(format_progress(speakers) if speakers else f"no voice sessions in {args.dir}")
            return 0
        if args.voice_command == "consent":
            folder = session_of(args.take.resolve())
            if folder is None:
                raise ConsentError(f"{args.take} is not inside a voice session folder")
            record = confirm_consent(folder, args.take)
            print(f"consent recorded for {record['speaker']} in {record['take']}")
            return 0
        if args.voice_command == "clean":
            return _clean(args.target, args.out)
    except (AudioError, CleanError, ConsentError, FileExistsError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


def _check(target: Path, as_json: bool = False, redo_only: bool = False) -> int:
    files = audio_files(target)
    if not files:
        print(json.dumps({"takes": []}) if as_json else
              f"no recordings (.wav, .m4a, .mp3 ...) in {target}")
        return 1
    reports = [check_file(f) for f in files]
    counts = summarize(reports)
    shown = [r for r in reports if r.verdict == REDO] if redo_only else reports
    usable, minutes = counts["good"] + counts["usable"], counts["usable_minutes"]
    folder = session_of(target.resolve())
    saved = save_quality(folder, reports) if folder else None
    if as_json:
        print(json.dumps({"usable": usable, "total": len(reports),
                          "usable_minutes": minutes, "verdicts": counts,
                          "saved": str(saved) if saved else None,
                          "takes": [r.to_dict() for r in shown]}, indent=2))
    else:
        for report in shown:
            print(format_report(report))
        print(f"\n{usable}/{len(reports)} takes usable, {minutes:.1f} minutes of speech "
              f"({counts['good']} good, {counts['usable']} usable, {counts['redo']} redo)")
        if saved:
            print(f"saved: {saved}")
    return 0 if usable == len(reports) else 1


def _clean(target: Path, out: Path | None) -> int:
    files = audio_files(target)
    if not files:
        print(f"no recordings (.wav, .m4a, .mp3 ...) in {target}")
        return 1
    folder = session_of(target.resolve())
    out = out or ((folder / "clean") if folder else target.resolve().parent / "clean")
    worse = 0
    for f in files:
        before = check_file(f)
        if f.suffix.lower() != ".wav":  # DeepFilterNet reads WAV only
            out.mkdir(parents=True, exist_ok=True)
            f = to_wav(f, out)
        cleaned = clean_file(f, out)
        after = check_file(cleaned)
        print(f"{f.name}: SNR {before.snr_db:.0f} -> {after.snr_db:.0f} dB, "
              f"{before.verdict} -> {after.verdict}  ({cleaned})")
        worse += after.verdict == REDO
    if worse:
        print(f"{worse} take(s) still need a re-take: cleaning can't fix voices over "
              "voices, strong echo or clipping.")
    return 1 if worse else 0


def _split(target: Path, out: Path | None, min_s: float, max_s: float,
           pause: float = 0.25) -> int:
    files = audio_files(target)
    if not files:
        print(f"no recordings (.wav, .m4a, .mp3 ...) in {target}")
        return 1
    folder = session_of(target.resolve())
    out = out or ((folder / "clips") if folder else target.resolve().parent / "clips")
    total = 0
    for f in files:
        clips = split_take(f, out, min_s, max_s, min_pause=pause)
        lengths = [clip_seconds(c) for c in clips]
        total += len(clips)
        shortest = f"{min(lengths):.1f}-{max(lengths):.1f} s" if lengths else "no speech found"
        print(f"{f.name}: {len(clips)} clips ({shortest})")
    print(f"{total} clips in {out}")
    return 0 if total else 1
