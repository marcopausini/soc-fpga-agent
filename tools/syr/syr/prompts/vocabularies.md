<!-- syr prompt: vocabularies, version 1 -->
# Vocabularies

- `type`: functional, performance, interface, operational, quality, environmental, design constraint, compliance. `element` only on a requirement of type interface.
- `verification`: inspection, analysis, demonstration, test.
- `mark` of a finding:
  - `contradiction`: a passage, another row, the row's own Value or Apply cell, or a parameter states a different value or behaviour for the same thing;
  - `condition-added`: a passage adds a condition under which the row applies, that the row does not hold;
  - `value-added`: a passage adds a value, range, default or unit for what the row states, that the row does not hold;
  - `packed`: the row or one of its nodes states several obligations that should be separate requirements;
  - `ambiguous`: a term or reference in the row can be read two ways that change what is built or verified;
  - `tbx`: the row or a passage it rests on holds TBD or TBR;
  - `assumption`: the row rests on something the source assumes and does not state.
- `effect` of an option of a finding:
  - `close`: the issue is closed with the option's text as its answer;
  - `reworded`: as `close`, and the finding's `reworded` text becomes a reworded child under the node the finding concerns (packed or ambiguous only);
  - `supersede <item>`: as `close`, and the other item the finding concerns replaces `<item>` (only on a finding that concerns two items, `<item>` one of them);
  - `open`: the issue stays open, the option's text added to it.
