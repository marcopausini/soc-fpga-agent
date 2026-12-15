"""ADA.R28 with ADA.R25: the forms a call kind's prompt shows are the forms its reply schema accepts. Each example of
each form named by a prompt validates against the reply schema of that kind (CA-6: the match prompt showed the
request form, which the match schema refuses)."""
import re

import jsonschema
import yaml

from archdef.calls import reply_schema
from archdef.common import PKG
from archdef.levels import task_text


def examples(kind):
    text = (PKG / "prompts/forms.md").read_text(encoding="utf-8")
    parts = {p.split("\n", 1)[0].strip(): p for p in re.split(r"(?m)^## ", text) if p.strip()}
    _, kinds = task_text(kind)
    for k in kinds:
        for block in re.findall(r"```yaml\n(.*?)```", parts.get(k, ""), re.S):
            yield k, yaml.safe_load(block)


def test_every_form_example_validates_against_its_kinds_reply_schema():
    bad = []
    for p in sorted((PKG / "prompts").glob("*.md")):
        kind = p.stem
        if kind in ("forms", "system", "rules"):
            continue
        schema = reply_schema(kind)
        if schema is None:
            continue
        for form, ex in examples(kind):
            if isinstance(ex, list):              # an item form's example is a list of entries of `items`
                ex = {"items": ex}
            errs = list(jsonschema.Draft202012Validator(schema).iter_errors(ex))
            if errs:
                bad.append(f"{kind}/{form}: {errs[0].message}")
    assert not bad, bad


def test_the_match_prompt_shows_the_match_form():
    _, kinds = task_text("match")
    assert kinds == ["match"]


def test_a_reply_section_the_kind_does_not_hold_fails_the_call():
    """L2 attempt 3: design and oldec replies put their decisions under `decisions`, opscen its scenarios under
    `context`; the schema let them pass and the driver read nothing. Now such a reply fails (ADA.R25) and is issued
    once more."""
    v = jsonschema.Draft202012Validator(reply_schema("design"))
    assert list(v.iter_errors({"decisions": [{"key": "d1", "kind": "decision"}]}))
    assert not list(v.iter_errors({"items": [{"key": "d1", "kind": "decision"}]}))
    assert list(jsonschema.Draft202012Validator(reply_schema("opscen")).iter_errors({"context": []}))


# CA-7: 5 of about 75 replies of the L2 runs did not parse as YAML ("mapping values are not allowed here", "while
# parsing a flow mapping", "while scanning for the next token"): free text written bare in a flow mapping, as the
# one-line flow examples of `prompts/forms.md` showed it. The examples are now in block style with every text quoted,
# and the system prompt of every call says so.
PROSE = re.compile(r"[\s:,\[\]{}#`'\"]")


def blocks():
    text = (PKG / "prompts/forms.md").read_text(encoding="utf-8")
    for part in re.split(r"(?m)^## ", text):
        if part.strip():
            for block in re.findall(r"```yaml\n(.*?)```", part, re.S):
                yield part.split("\n", 1)[0].strip(), block


def test_no_form_example_holds_an_unquoted_text():
    bad = []
    line = re.compile(r"^\s*(?:-\s+)?('[^']*'|[^\s'\"{\[][^:]*?):\s+(\S.*)$")
    for form, block in blocks():
        for ln in block.splitlines():
            m = line.match(ln)
            if m and m.group(2)[0] not in "'\"[{" and PROSE.search(m.group(2)):
                bad.append(f"{form}: {ln.strip()}")
    assert not bad, bad


def test_no_form_example_holds_prose_bare_or_in_a_flow_mapping():
    bad = []
    for form, block in blocks():
        stack = []
        for tok in yaml.scan(block):
            if isinstance(tok, (yaml.FlowMappingStartToken, yaml.FlowSequenceStartToken)):
                stack.append(isinstance(tok, yaml.FlowMappingStartToken))
            elif isinstance(tok, (yaml.FlowMappingEndToken, yaml.FlowSequenceEndToken)):
                stack.pop()
            elif isinstance(tok, yaml.ScalarToken) and PROSE.search(tok.value):
                if tok.plain:
                    bad.append(f"{form}: bare {tok.value!r}")
                elif any(stack):
                    bad.append(f"{form}: in a flow mapping {tok.value!r}")
    assert not bad, bad


def test_the_system_prompt_asks_for_block_style_and_quoted_texts():
    system = (PKG / "prompts/system.md").read_text(encoding="utf-8")
    flat = " ".join(system.split())
    assert "Write the reply in block style" in flat
    assert "Quote every text value in single quotes, doubling an embedded single quote" in flat
    assert "Never write prose in a flow mapping" in flat
    example = re.search(r"\(`(text: '.*?')`\)", flat).group(1)
    assert yaml.safe_load(example) == {"text": "The host's tone: one step."}
