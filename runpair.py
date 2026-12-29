"""Compare two JUnit XML reports without equating missing tests with fixes."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from html import escape
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

MAX_BYTES = 16 * 1024 * 1024
BAD = {"failed", "error"}
CATEGORIES = ("Regressed", "Still failing", "New failure", "Missing", "Now skipped",
              "Ambiguous", "Retried", "Fixed", "Added", "Resumed", "Unchanged")
REVIEW = set(CATEGORIES[:7])


@dataclass(frozen=True)
class Change:
    scope: str
    name: str
    before: str
    after: str
    category: str


def tag(node):
    return node.tag.rpartition("}")[2]


def read_report(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("report exceeds 16 MiB")
    text = raw.decode("utf-8-sig")
    if "<!DOCTYPE" in text or "<!ENTITY" in text or "\x00" in text:
        raise ValueError("use UTF-8 XML without DTDs or entity declarations")
    root = ET.fromstring(text)
    if tag(root) not in {"testsuites", "testsuite"}:
        raise ValueError("expected a JUnit testsuite or testsuites root")
    runs = defaultdict(list)
    for suite in root.iter():
        if tag(suite) != "testsuite":
            continue
        for case in suite:
            if tag(case) != "testcase":
                continue
            name = case.get("name", "")
            if not name.strip():
                raise ValueError("testcase without a name")
            scope = case.get("classname") or case.get("file") or suite.get("name", "")
            signals = {tag(child) for child in case}
            status = case.get("status", "").strip().lower()
            if "error" in signals or status == "error":
                state = "error"
            elif "failure" in signals or status in {"failed", "failure"}:
                state = "failed"
            elif "skipped" in signals or status in {"skipped", "notrun", "disabled", "ignored"}:
                state = "skipped"
            elif signals & {"flakyFailure", "flakyError", "rerunFailure", "rerunError"}:
                state = "retried"
            elif status in {"", "run", "pass", "passed", "success"}:
                state = "passed"
            else:
                state = "unknown"
            runs[(scope, name)].append(state)
    if not runs:
        raise ValueError("no test cases found, check the report or test selection")
    return dict(runs)


def label(values):
    if not values:
        return "absent"
    return values[0] if len(values) == 1 else f"{len(values)} results"


def classify(a, b):
    if "unknown" in (a, b) or a.endswith(" results") or b.endswith(" results"):
        return "Ambiguous"
    if b == "absent":
        return "Missing"
    if b in BAD:
        if a in BAD:
            return "Still failing"
        return "Regressed" if a == "passed" else "New failure"
    if b == "skipped" and a not in {"absent", "skipped"}:
        return "Now skipped"
    if "retried" in (a, b):
        return "Retried"
    if a == "absent":
        return "Added"
    if a in BAD and b == "passed":
        return "Fixed"
    if a == "skipped" and b == "passed":
        return "Resumed"
    return "Unchanged"


def compare(before, after):
    rows = []
    for key in before.keys() | after.keys():
        a, b = label(before.get(key)), label(after.get(key))
        rows.append(Change(*key, a, b, classify(a, b)))
    return sorted(rows, key=lambda r: (CATEGORIES.index(r.category), r.scope, r.name))


def summary(rows):
    counts = Counter(r.category for r in rows)
    review = sum(counts[c] for c in REVIEW)
    return counts, review


def markdown(rows):
    counts, review = summary(rows)
    lines = ["### Test comparison", "",
             f"**{counts['Fixed']} fixed** · {review} to review · {len(rows)} test identities", "",
             "| Change | Count |", "| --- | ---: |"]
    lines.extend(f"| {c} | {counts[c]} |" for c in CATEGORIES if counts[c])
    lines += ["", "Only a single failure or error followed by a single pass counts as fixed.",
              "Counts cover the supplied reports. Tests absent from both are invisible.", ""]
    return "\n".join(lines)


def report(rows):
    counts, review = summary(rows)
    title = f"{review} to review" if review else "No review flags"
    body = []
    for row in rows:
        group = "review" if row.category in REVIEW else "fixed" if row.category == "Fixed" else "other"
        body.append(f'<tr data-kind="{group}"><td><small>{escape(row.scope)}</small>'
                    f'<code>{escape(row.name)}</code></td><td>{row.before}</td>'
                    f'<td>{row.after}</td><td><b>{row.category}</b></td></tr>')
    html = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    return (html.replace("@@TITLE@@", title).replace("@@N@@", str(len(rows)))
            .replace("@@FIXED@@", str(counts["Fixed"])).replace("@@REVIEW@@", str(review))
            .replace("@@UNCHANGED@@", str(counts["Unchanged"]))
            .replace("@@MD@@", escape(markdown(rows))).replace("@@ROWS@@", "\n".join(body)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--html", type=Path, help="interactive local report with test names")
    parser.add_argument("--markdown", type=Path, help="counts only, suitable for PRs")
    parser.add_argument("--check", action="store_true", help="exit 1 for any review flags")
    args = parser.parse_args(argv)
    try:
        files = [p.resolve() for p in (args.before, args.after, args.html, args.markdown) if p]
        if len(set(files)) != len(files):
            raise ValueError("use separate paths for both inputs and each output")
        rows = compare(read_report(args.before), read_report(args.after))
        md = markdown(rows)
        if args.html:
            args.html.write_text(report(rows), encoding="utf8")
        if args.markdown:
            args.markdown.write_text(md, encoding="utf8")
        print(md, end="")
        return int(args.check and bool(summary(rows)[1]))
    except (OSError, ValueError, ET.ParseError) as error:
        print(f"RunPair: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
