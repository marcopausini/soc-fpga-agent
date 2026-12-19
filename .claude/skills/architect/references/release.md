# Release and re-check

Spec §8, `ELI` §4. Each release is the release approval of methodology §5 at a gate, given by the approver of that gate (SKILL.md step 4, spec §8), with a Git tag on `main` of the project repository, pushed; the earlier tag stays. Not an activity: no blind reading.

| Approved at | Tag |
|---|---|
| Catalogue gate | `eli-opscon-v<n>` |
| Device gate | `sya-part-<type>-v<n>`, holding `arch/model/parts/<type>.yaml` as approved (`check_structure.py` reads it) |
| Structure gate | `sya-level1-v<n>`; a thread released before level 1, its mapping approved with it and `check_scenarios.py` and `check_element.py` on its modules passing: its `agrees_with` written, `sya-<thread>-v<n>` |
| Scenario gate | the thread's `agrees_with` (the catalogue, level-1 and device-model tags) written, `sya-<thread>-v<n>` |
| Element gate | `sya-<module>-v<n>` |
| Release gate of a thread (below) | the thread's `agrees_with` written, `sya-<thread>-v<n>` |

`<n>` is the next number of that name. After a tag of the catalogue, of level 1 or of a device model, the re-check below.

## Thread

Packages a thread after activities 3 and 4: one revision of the approved products, then the release. Reference run RUN-025.

| Budget | Limit |
|---|---|
| Tokens written | 0.6 M (RUN-025: 0.31 M) |
| Question rounds | 3 of at most 4 units, gate included |

1. **Complete**: every module of the thread passes `check_element.py`; `check_opscon.py`, `check_structure.py`, `check_scenarios.py` OK.
2. **Consistency** across the model, the flows and the module specifications: one term per state, one value per parameter, every method a flow calls still declared. Propose each edit; a `SYR` text is flagged as an issue (kind `finding`, owner the source authority), never edited.
3. **Open issues** of the thread in one table, by owner (`release_issues.py <project> <thread>`: the issues the thread's view, its elements, their device models and module folders and the allocations of its requirements cite), each classed: parameter for the software (a TBD the driver or application takes as a parameter), missing driver method, µarch, `SYR` revision, later thread, or blocking the release. No answer invented. An issue without an owner of `issues.owners`: propose one, by its kind (`SYR` spec §1.1).
4. **Gaps** the earlier gates left undecided: one unit each, with options.
5. **Package** `arch/release/<thread>-v<n>/`: the thread's structure view and every sequence diagram rendered to SVG (`plantuml` skill); `README.md`, one page for the SW and verification teams: what it holds, where the flows, driver methods (`spec.yaml#methods`) and verification scenarios are, the open issues that concern them, each with its owner (for the SW team in two parts: the issues it answers, owner software team; the issues it waits for, class parameter for the software or a meaning of a value it uses), what it does not hold (RTL, testbench, µarch).
6. **Release gate**: `release_issues.py` exits 0 (every open issue of the thread names an owner of `issues.owners`, AD-22); the edits, the issue table, the answers, the package. After approval: write `agrees_with`, commit, tag.

## Re-check

After a new tag of a device model: `check_structure.py` on level 1, once level 1 exists. After a new tag of level 1 or of a device model: for every released thread (a thread file with `agrees_with`), `check_scenarios.py` and `check_element.py` on each of its modules. After a new tag of the catalogue: the same, for the threads whose scenarios it changed, and `check_element.py` on the modules whose scope its `coverage.uncovered` changed. Show the result at the **re-check gate**: the checks run and their results; with no failure and no open contradiction issue on the products checked, the reviewer the project authority names may approve it, recorded as SKILL.md step 4 says. Each failure is a change of that thread: made by activity 3 or 4, approved at its scenario or element gate, released under a new tag; a failure of level 1, a change of level 1 approved at the structure gate.
