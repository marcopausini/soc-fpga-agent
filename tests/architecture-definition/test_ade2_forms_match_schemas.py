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
