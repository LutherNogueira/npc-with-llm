import zipfile
from datetime import date

from agent_service.linkedin_import import END, START, ExportSource, build_block, main, replace_block

PROFILE = (
    "First Name,Last Name,Maiden Name,Address,Birth Date,Headline,Summary,Industry\n"
    'Ana,Silva,,"Rua Secreta 42",1 Jan 1990,Data Engineer,"Builds pipelines.\nLoves games.",Software\n'
)
POSITIONS = (
    "Company Name,Title,Description,Location,Started On,Finished On\n"
    "Acme,Data Engineer,Pipelines in Python,Remote,Mar 2024,\n"
    "OldCo,Analyst,,Lisbon,Jan 2020,Feb 2024\n"
)
POSITIONS_ENDED = (
    "Company Name,Title,Description,Location,Started On,Finished On\n"
    "OldCo,Analyst,,Lisbon,Jan 2020,Feb 2024\n"
)
SKILLS = "Name\nPython\nSQL\n"
EDUCATION_WITH_NOTES = (
    "Notes:\n\"Some preamble LinkedIn adds\"\n\n"
    "School Name,Start Date,End Date,Notes,Degree Name,Activities\n"
    "USP,2015,2019,,BSc Computer Science,\n"
)


def make_zip(tmp_path, files):
    path = tmp_path / "export.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, text in files.items():
            zf.writestr(f"Basic_LinkedInDataExport/{name}", text)
    return path


def test_block_has_profile_positions_education_and_skills(tmp_path):
    src = ExportSource(make_zip(tmp_path, {
        "Profile.csv": PROFILE, "Positions.csv": POSITIONS,
        "Skills.csv": SKILLS, "Education.csv": EDUCATION_WITH_NOTES,
    }))
    block = build_block(src, today=date(2026, 12, 7))
    assert block.startswith(START) and block.endswith(END)
    assert "2026-12-07" in block
    assert "- Headline: Data Engineer" in block
    assert "Builds pipelines. Loves games." in block
    assert "Current position: Data Engineer at Acme (since Mar 2024)." in block
    assert "Analyst at OldCo (Jan 2020 – Feb 2024)" in block
    assert "BSc Computer Science, USP (2015 – 2019)" in block
    assert "Python, SQL" in block


def test_private_profile_fields_are_never_copied(tmp_path):
    src = ExportSource(make_zip(tmp_path, {"Profile.csv": PROFILE}))
    block = build_block(src)
    assert "Rua Secreta" not in block and "1990" not in block


def test_no_open_position_means_no_current_job(tmp_path):
    src = ExportSource(make_zip(tmp_path, {"Positions.csv": POSITIONS_ENDED}))
    block = build_block(src)
    assert "no current job position" in block
    assert "Current position" not in block


def test_extracted_folder_works_too(tmp_path):
    folder = tmp_path / "export"
    folder.mkdir()
    (folder / "Positions.csv").write_text(POSITIONS, encoding="utf-8")
    assert "at Acme" in build_block(ExportSource(folder))


def test_replace_keeps_the_rest_of_facts():
    facts = f"# Facts\n- keep me\n\n{START}\nold\n{END}\n\n## After\n- also keep\n"
    out = replace_block(facts, f"{START}\nnew\n{END}")
    assert "old" not in out and "new" in out
    assert "- keep me" in out and "- also keep" in out


def test_replace_appends_when_no_block_yet():
    out = replace_block("# Facts\n- a\n", f"{START}\nnew\n{END}")
    assert out.endswith(f"{END}\n") and "- a" in out


def test_main_writes_facts(tmp_path):
    facts = tmp_path / "facts.md"
    facts.write_text("- **coin-collector**: kept\n", encoding="utf-8")
    export = make_zip(tmp_path, {"Positions.csv": POSITIONS})
    assert main([str(export), "--facts", str(facts)]) == 0
    text = facts.read_text(encoding="utf-8")
    assert "- **coin-collector**: kept" in text and "at Acme" in text


def test_markup_in_text_cannot_break_the_file(tmp_path):
    positions = (
        "Company Name,Title,Description,Location,Started On,Finished On\n"
        "Evil,**Boss**,\"end --> <!-- linkedin:end -->\",,Jan 2020,\n"
    )
    block = build_block(ExportSource(make_zip(tmp_path, {"Positions.csv": positions})))
    assert block.count(END) == 1 and "**" not in block
