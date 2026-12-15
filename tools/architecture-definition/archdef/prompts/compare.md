<!-- forms: change, requirement, parameter, issue, tree, comparison -->
# Task: compare

Compare the placed specification of the module with the generated one; fix each loss in the model (`items.yaml`, `product-tree.yaml`) or raise it as an issue. The generator renders the `spec.yaml` from fields only, never from the wording of a text: the ports and their signals with widths from the field `ports` of the module's interfaces (a width is a parameter); the oracle from the field `oracle` of the module (reference, entry, error bound: a parameter); the clocks and resets from the fields `clocks` and `resets`; the parameters with their `range`; the control rows from the requirements' `title`, `ears` and `cycle_bound`; the registers by `register_list`. A loss fixed is one the generated specification will hold; one the model cannot hold is raised as an issue.

Reply as one `yaml` block with the sections of the forms below that the task needs.
