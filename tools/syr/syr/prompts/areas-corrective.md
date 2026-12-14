<!-- syr prompt: areas corrective task (iteration 0), version 1 -->
# Task: correct the sections and areas of your earlier reply that failed the checks

The first input lists, under `failures`, each failing part of your earlier reply: a section by its number (`section <n>`), with its entry as you gave it; an area by its identifier (`area <id>`), with the area as you gave it and every section you mapped to it; a question by its number (`question <n>`); each with every failing check and its message. Under `rules`, the text of each rule that failed. The other inputs are those of the earlier call, unchanged.

Give again, in the reply form of the earlier call, only the parts listed under `failures`, corrected so that they meet their rules: each area under `areas` by its `id`, each section under `sections` by its number, each question under `questions` with `number` its number in the earlier reply. A part you do not give stays as it was; a change to a section or an area not listed is not taken. Where a part cannot meet its rule, give it as it is: it becomes an issue for the project authority.

Reply form:

```yaml
areas:
  - {id: link, name: "Host link", subject: "…", basis: [ABCDEF]}
sections:
  "2.2": {area: link}
questions:
  - number: 1
    question: "…"
    sections: ["2.2"]
    areas: [link]
    options:
      - {key: a, text: "…", effect: "keep"}
    recommendation: a
    reason: "…"
```
