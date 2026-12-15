<!-- forms: tree, parameter, doubt -->
# Task: struct

Write the structure of the group given: elements, the fields of the type element and the instance elements, interfaces with ports and signals, clocks, resets, crossings, modes, budgets, oracle. For a module used more than once, write its `clocks` and `resets` on each instance element, with its interface ends: each instance element holds its clock domain, and the module's specification takes the clocks from its instance elements; the type element holds the driver methods and the register list by reference. Keep the clock domains and fields already declared in `product-tree.yaml`; cite the registers of `registers.yaml` by reference.

Reply as one `yaml` block with the sections of the forms below that the task needs.
