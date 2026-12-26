# Plan the walkthrough style

`research_style` reads the repository's code map and writes two files in the job folder.
`style_guide.md` explains the recommended opening and pacing. `style.json` stores the
settings that `plan_demo` applies before cutting shots to fit `SHOWCASE_DEMO_SECONDS`.

```bash
showcase run ./my-project --until research_style
showcase resume JOB --until plan_demo
```

Replace `JOB` with the printed job path. Check `demo_plan.md` to see the chapter
order, timings and cuts. The planner keeps the introduction first. It then favors
the architecture chapter if the code map has internal imports, the entry chapter
if there are entry points, or the run chapter otherwise. If the preferred chapter
has no source material, the planner keeps the available chapters in their usual order.

## Learn from previous previews

Set `SHOWCASE_STYLE_REFERENCE` in your shell or `.env` before running the stage.
It accepts a local preview folder or its `review.json`. To compare several previews,
separate their paths with `;` on Windows or `:` on Linux and macOS.

```dotenv
SHOWCASE_STYLE_REFERENCE=jobs/example/video/preview-123456789abc/review.json
```

The stage reads shot metadata from the selected reports. It keeps aggregate counts
and timings, leaving out source paths and transcripts. It works offline and makes
no claims about online video trends. Use `showcase inspect-preview PREVIEW` separately
if you want to verify the media in a reference folder.

Each preview contributes one vote based on its first non-title shot. A terminal
suggests the run chapter, a diagram suggests architecture, and code suggests an
entry point or architecture. Ties and title-only results use the repository default.
The stage uses median shot durations to set code and diagram times within 5–15 seconds
and the minimum title time within 3–8 seconds. Terminal timing and simulated labels
still come from the current job. The final video can run longer to fit narration.

To compare different references on an existing job, update the setting and run
`showcase reset JOB --from research_style`, then `showcase resume JOB`. Resetting
withdraws approval because the video may change. Ordinary resumes reuse the saved
profile without reopening the reference previews.
