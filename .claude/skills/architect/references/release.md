# Release of a thread

Spec §8. Closes a thread after activities 1 to 4: one revision of the approved products, then the release. Not an activity: no blind reading. Reference run RUN-025.

| Budget | Limit |
|---|---|
| Tokens written | 0.6 M (RUN-025: 0.31 M) |
| Question rounds | 3 of at most 4 units, gate included |

## Steps

1. **Complete**: every module of the thread passes `check_element.py`; `check_structure.py`, `check_scenarios.py` OK.
2. **Consistency** across the model, the flows and the module specifications: one term per state, one value per parameter, every method a flow calls still declared. Propose each edit; a `SYR` text is flagged as an issue, never edited.
3. **Open issues** of the thread in one table, each classed: SW team (a TBD the driver or application takes as a parameter), µarch, `SYR` revision, later thread, or blocking the release. No answer invented.
4. **Gaps** the earlier gates left undecided: one unit each, with options.
5. **Package** `arch/release/<thread>-v<n>/`: the structure view and every sequence diagram rendered to SVG (`plantuml` skill); `README.md`, one page for the SW and verification teams: what it holds, where the flows, driver methods (`spec.yaml#methods`) and verification scenarios are, the open issues that concern them, what it does not hold (RTL, testbench, µarch).
6. **Release gate**: the edits, the issue table, the answers, the package. After approval: commit, tag `sya-<thread>-v<n>` on `main` of the project repository, push the tag.
