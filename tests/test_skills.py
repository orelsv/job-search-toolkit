"""Guards on the skill files themselves.

A skill is instructions to a model, so nothing here can enforce what the model
does. What it can enforce is that the repository never again *tells* it to put
advert text on a command line -- the defect closed in `job-scan-merge`
(75f6b31) and then found sitting in `job-package` a day later.
"""

import re
from pathlib import Path

SKILLS = sorted((Path(__file__).resolve().parents[1] / "skills").rglob("SKILL.md"))

# Every field whose value originates in a job advert. A company name read back
# out of data/applications.yaml is no safer: record.py stores it verbatim.
UNTRUSTED_FLAGS = ("--company", "--role", "--job-link", "--location", "--notes")

# The security pass walked the first version past the guard with ```sh. The
# repo already contains non-bash fences, so the habit exists here.
_FENCE = re.compile(r"```(?:bash|sh|shell|console|zsh)\n(.*?)```", re.S)

# Building the YAML with a shell heredoc puts the advert text back on a
# command line one layer earlier -- the same `$(...)` execution, before
# record.py ever sees it. Both skills forbid it in prose; this checks it.
_SHELL_WRITERS = ("<<", "printf ", "echo ", "tee ")


def _shell_lines(text: str) -> list[str]:
    """One shell command per entry, continuations joined.

    Splitting on physical lines made this guard useless: the pre-fix Step 6
    was caught only because `--company` happened to sit on the same line as
    `record.py`. Moving one backslash past it — the shape docs/WORKFLOW.md
    already uses — walked the identical command straight through.
    """
    return [
        line
        for block in _FENCE.findall(text)
        for line in block.replace("\\\n", " ").splitlines()
    ]


def test_there_are_skills_to_check():
    """Without this, a glob that matched nothing would pass the test below."""
    assert {p.parent.name for p in SKILLS} == {
        "job-package", "job-scan-merge", "job-followup"
    }, "a skill appeared or moved; the sweep below only covers what it finds"


def test_no_skill_puts_advert_text_on_a_record_command_line():
    offenders = [
        f"{skill.parent.name}: {line.strip()}"
        for skill in SKILLS
        for line in _shell_lines(skill.read_text(encoding="utf-8"))
        if "record.py" in line and any(f in line for f in UNTRUSTED_FLAGS)
    ]
    assert not offenders, (
        "advert text must reach record.py through --from-file, not a flag: "
        + "; ".join(offenders)
    )


def test_the_guard_survives_a_line_break(tmp_path):
    """The review broke the first version of this file with one backslash.

    A physical-line grep caught the pre-fix Step 6 by luck. The identical
    command, wrapped the way docs/WORKFLOW.md wraps it, walked through.
    """
    skill = tmp_path / "job-package" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(
        "```bash\n"
        "uv run python scripts/record.py \\\n"
        '  --company "..." --role "..." --status applied\n'
        "```\n",
        encoding="utf-8",
    )

    lines = _shell_lines(skill.read_text(encoding="utf-8"))
    offending = [
        line for line in lines
        if "record.py" in line and any(f in line for f in UNTRUSTED_FLAGS)
    ]
    assert offending, "a wrapped command hid the flags from the guard"


def test_no_skill_builds_a_yaml_file_with_a_shell(tmp_path):
    """The heredoc is the bypass that matters.

    The instruction is now "write a YAML file", and the obvious shell way to
    do that is `cat > rec.yaml <<EOF` with the company name inlined -- which
    restores the identical `$(...)` execution one layer earlier, where
    record.py never sees it. Both skills forbid it in prose; prose enforces
    nothing.
    """
    offenders = [
        f"{skill.parent.name}: {line.strip()}"
        for skill in SKILLS
        for line in _shell_lines(skill.read_text(encoding="utf-8"))
        if ".yaml" in line and any(w in line for w in _SHELL_WRITERS)
    ]
    assert not offenders, (
        "a YAML file for record.py must be written with a file-writing tool: "
        + "; ".join(offenders)
    )
