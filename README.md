# RunPair

**Which failing tests actually passed on the next run?** RunPair compares two JUnit XML files offline. It produces a Markdown summary for a pull request and a searchable HTML report for local review.

In the included example, five failures and errors drop to zero. Only **two** are confirmed fixes. One test vanished, one was skipped, and one appeared twice. RunPair flags all three for review.

## Try it in 30 seconds

Use Python 3.10 or later. There are no dependencies to install. From the repository root, run

```sh
python3 runpair.py examples/before.xml examples/after.xml --html demo.html --markdown summary.md
```

Open `demo.html` in a browser and click **To review**. Use the search field to filter by class, name or status. **Save PR summary** exports the aggregate counts for the whole comparison, even while a filter is active.

| Before | After | Interpretation |
| --- | --- | --- |
| Failed or errored | Passed once | Fixed |
| Failed or errored | Skipped or absent | Now skipped or missing |
| Passed | Failed or errored | Regressed |
| Any | Duplicate or unknown outcome | Ambiguous |
| Absent | Passed | Added |

## Use with pytest

Keep the selection and environment consistent. If you wrote regression tests, include them on both sides of the comparison.

```sh
# Run against the original implementation and retain its XML even when tests fail.
python3 -m pytest tests/ --junitxml=before.xml
# Apply the implementation change, then run the same test selection.
python3 -m pytest tests/ --junitxml=after.xml
python3 runpair.py before.xml after.xml --check --html review.html --markdown evidence.md
```

Default mode prints Markdown and exits 0 after a successful comparison. With `--check`, exit 1 means at least one failure, regression, missing test, new skip, explicit retry or ambiguous identity needs attention. Exit 2 indicates an input or output error. Keep your test runner's exit status as a separate CI check.

## What the comparison can establish

- Each key is the exact test class and case name, including parameter suffixes. If class is missing, the file or suite name provides the scope. Repeated keys on either side need review. Renamed cases can appear as missing and added.
- Standard failure, error and skipped child elements take precedence. RunPair also recognizes common status attributes and explicit retry markers. A testcase with no such marker or status follows the usual JUnit convention of a pass.
- Only cases present in at least one file can be compared. Entirely deselected tests, silent retries, suite-level failures and the cause of a fix cannot be inferred. Use the same test runner and settings.
- Each input must be a UTF-8 JUnit report of up to 16 MiB without a DTD. Markdown excludes names, paths, stack traces and console logs. HTML contains the test identities. Check it for sensitive parameter values before sharing. No network requests or external assets are needed.

## Evidence from a real patch

I built this for the SWoC Season 7 Codex challenge after reviewing data-validation regressions. I used Codex to implement the matcher, write tests and check the report against two fresh pytest runs. In the same 31 selected cases, 6 failed before the patch, then all 31 passed. RunPair reported 6 fixed and 25 unchanged. Four Parquet tests were excluded from both runs, so the comparison makes no claim about them. The examples in this repository are synthetic.

## Development

```sh
python3 -m unittest discover -s tests -v
```

The tests cover repeated keys, malformed input, nested suites, retry markers, escaped names, regression labels, output files and CI exit codes. The HTML template lives next to the Python script.
