"""Import the author's LinkedIn data export into persona/facts.md.

The Keeper never reads LinkedIn live: LinkedIn needs a login and has no public
profile API. Instead, the author downloads the official export (LinkedIn >
Settings > Data privacy > Get a copy of your data) and runs:

    python -m agent_service.linkedin_import path/to/Basic_LinkedInDataExport.zip

Only these fields are read: the profile headline and summary, positions,
education and skills. Everything else in the export (address, birth date,
messages, connections...) is never opened. The result replaces the block between
the LINKEDIN markers in facts.md; the rest of the file is left as it is.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import zipfile
from datetime import date
from pathlib import Path

START = "<!-- linkedin:start -->"
END = "<!-- linkedin:end -->"
MAX_TEXT = 300
MAX_SKILLS = 15

FACTS_PATH = Path(__file__).resolve().parent.parent / "persona" / "facts.md"


class ExportSource:
    """Reads named CSV files from a LinkedIn export, as a .zip or an extracted folder."""

    def __init__(self, path: Path):
        self.path = path

    def read(self, name: str) -> str | None:
        if self.path.is_dir():
            hits = [p for p in self.path.rglob("*.csv") if p.name.lower() == name.lower()]
            return hits[0].read_text(encoding="utf-8-sig") if hits else None
        with zipfile.ZipFile(self.path) as zf:
            for entry in zf.namelist():
                if entry.rsplit("/", 1)[-1].lower() == name.lower():
                    return zf.read(entry).decode("utf-8-sig")
        return None


def rows(text: str | None, key: str) -> list[dict[str, str]]:
    """CSV rows, skipping any "Notes:" preamble LinkedIn puts above the header.
    `key` is a column that must appear in the header line."""
    if not text:
        return []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if key.lower() in line.lower():
            reader = csv.DictReader(io.StringIO("\n".join(lines[i:])))
            return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader]
    return []


def clean(text: str, limit: int = MAX_TEXT) -> str:
    """One line, no markup that could break facts.md or the prompt, capped in length."""
    text = re.sub(r"\s+", " ", text.replace("<!--", "").replace("-->", "")).strip()
    text = text.replace("**", "")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def span(start: str, end: str) -> str:
    if start and end:
        return f" ({start} – {end})"
    if start:
        return f" (since {start})"
    return ""


def build_block(source: ExportSource, today: date | None = None) -> str:
    today = today or date.today()
    out: list[str] = []

    profile = rows(source.read("Profile.csv"), "Headline")
    if profile:
        p = profile[0]
        if p.get("Headline"):
            out.append(f"- Headline: {clean(p['Headline'])}")
        if p.get("Summary"):
            out.append(f"- About: {clean(p['Summary'], 600)}")

    positions = rows(source.read("Positions.csv"), "Company Name")
    current = [p for p in positions if p.get("Company Name") and not p.get("Finished On")]
    past = [p for p in positions if p.get("Company Name") and p.get("Finished On")]
    if current:
        for p in current:
            title = clean(p.get("Title", "")) or "a role"
            out.append(f"- Current position: {title} at {clean(p['Company Name'])}{span(p.get('Started On', ''), '')}.")
    else:
        out.append("- The Architect has no current job position: no employer right now.")
    if past:
        out.append("- Previous positions:")
        for p in past:
            title = clean(p.get("Title", ""))
            line = f"  - {title + ' at ' if title else ''}{clean(p['Company Name'])}"
            line += span(p.get("Started On", ""), p.get("Finished On", ""))
            if p.get("Description"):
                line += f": {clean(p['Description'])}"
            out.append(line)

    education = rows(source.read("Education.csv"), "School Name")
    if education:
        out.append("- Education:")
        for e in education:
            if not e.get("School Name"):
                continue
            degree = clean(e.get("Degree Name", ""))
            line = f"  - {degree + ', ' if degree else ''}{clean(e['School Name'])}"
            out.append(line + span(e.get("Start Date", ""), e.get("End Date", "")))

    skills = [clean(s["Name"], 60) for s in rows(source.read("Skills.csv"), "Name") if s.get("Name")]
    if skills:
        out.append(f"- Skills listed on LinkedIn: {', '.join(skills[:MAX_SKILLS])}.")

    header = f"## From LinkedIn (export imported on {today.isoformat()})"
    return "\n".join([START, header, "", *out, END])


def replace_block(facts: str, block: str) -> str:
    """Swap the marked block in facts.md, or append one if there is none yet."""
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), flags=re.DOTALL)
    if pattern.search(facts):
        return pattern.sub(lambda _: block, facts, count=1)
    return facts.rstrip("\n") + "\n\n" + block + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("export", type=Path, help="LinkedIn export .zip, or its extracted folder")
    parser.add_argument("--facts", type=Path, default=FACTS_PATH, help="facts.md to update")
    parser.add_argument("--dry-run", action="store_true", help="print the block, write nothing")
    args = parser.parse_args(argv)

    if not args.export.exists():
        print(f"Not found: {args.export}", file=sys.stderr)
        return 2
    block = build_block(ExportSource(args.export))
    if args.dry_run:
        print(block)
        return 0
    facts = args.facts.read_text(encoding="utf-8")
    args.facts.write_text(replace_block(facts, block), encoding="utf-8")
    print(f"Updated {args.facts}. The Keeper uses it from the next turn on.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
