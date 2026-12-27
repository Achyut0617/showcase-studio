# Check a short walkthrough with Caption Clock

Use the [included Node.js example](../examples/caption-clock/README.md) to check one
small project from analysis through review. Start in the Studio checkout with
the Python environment activated. The sample needs no third-party Node packages.

## Establish the expected result

From `examples/caption-clock`, run `npm start`. The input is 62500 milliseconds
and the output should be `00:01:02,500`. Run `npm test` for five checks, including
invalid inputs. Return to the Studio root. These checks run the sample directly.
Studio records commands separately in its Docker sandbox.

## Run the pilot

For recorded output, confirm `docker info` succeeds and build the sandbox with
`docker build -t showcase-sandbox:base sandbox/`. For local analysis, start Ollama
and use a model listed by `ollama list`. These PowerShell settings select the
small model used in the pilot. Change the tag if needed.

```powershell
$env:SHOWCASE_LLM_PROVIDER = "ollama"
$env:SHOWCASE_LLM_MODEL = "qwen2.5:1.5b"
$env:SHOWCASE_DEMO_SECONDS = "55"
showcase doctor
showcase run examples/caption-clock --until write_script
```

## Check the first draft before editing

- In `logs/llm_usage.jsonl`, look for the requested model and any retry.
- In `brief.json`, check that `index.js` reads the argument and `clock.js` formats
  the timestamp. Look for the example command and output. Check for invented paths.
- In `run_report.json`, require `simulated=false` and three successful steps
  before claiming a real run. Check the timestamp and the five passing checks
  in the captured output. A simulated run can still produce a useful script.
- In `demo_script.json`, find `npm start` and check the simulation label.
  Compare `narration/script.txt` with the original README and actual results.

Replace JOB with the printed job directory. Run `showcase resume JOB` with the
[media tools](local-preview.md) installed. The 55 seconds are a planning target.
Speech can extend the final cut. Open the printed review page to check the video,
subtitles and transcript. Packaging requires a separate approval.
