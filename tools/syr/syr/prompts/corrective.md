<!-- syr prompt: corrective task, version 1 -->
# Task: correct the items of your earlier reply that failed the checks

The first input lists, under `failures`, each item of your earlier reply that failed a check of the reply: its `key` (or the identifier of the row or node it concerns), the item as you gave it, and each check with its message; under `rules`, the text of each rule that failed. The other inputs are the inputs of the earlier call, unchanged.

Give each failing item again, corrected so that it meets its rules, under the same key and in the same reply form as the earlier call: a finding under `findings` by its `key`, a row or node under `rows` by its `id` (a row of a split by its `row`), a proposal under `proposals` by its `key`. Give only the corrected items; an item you do not give stays as it was. Do not change the type of an item. Where an item cannot meet its rule, give it as it is: it becomes an issue for the project authority.
