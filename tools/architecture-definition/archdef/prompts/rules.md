# The rules of the checks (method revision 2, AD §8, "Fails when")

The text of each rule, carried in a corrective call (ADA.R57). One section per rule.

## schema

An item does not hold the form of its kind in the graph schema (AD §7): a field missing, a field unknown, or a value outside its form

## vocabulary

A kind, subtype, type, status or level spelled outside the vocabulary of AD §7

## link-kind

A link of a kind that the item's kind may not hold

## direction

A link in the wrong direction for its kind

## dangling

A link to no item of the model, the inputs or the product tree

## cycle

A cycle of `derives-from` links

## quote

A quote anchor whose exact text is not in the passage it names

## tree-ref

An element reference to no element of the product tree

## allocation

A requirement at level `pl` or `ps`, or at system level once allocation is declared, has no `allocated-to` and is realized by no scenario (an inner node or a stated requirement whose leaves differ in their targets is allocated when each of its leaves is); a requirement at level `pl` or `ps` with more than one `allocated-to` target, other than an interface requirement allocated to its interface and to one module or instance element at an end of it

## interface-ends

An interface has other than two ends

## hsi

A PS–PL interface (§7) declares no HSI class; class `full` lacks register blocks, apply class or timing, or at level `pl` its registers by reference; class `reference` lacks the `ext-ref` to the vendor's register documentation; class `none` lacks its reason

## tree-form

A parent at a level the child cannot have; a developed `pl` or `ps` element without owner; methods under an element that is not `pl`, or under an instance element; `functions` under an element that is no PS component; method, function or instance names, or keys, not unique; an `instance-of` link from an element that is not at level `pl`, or to an element that is no PL module; an interface end at a type element that has instance elements; a reference to an instance element that is not `instance-of` the module it is named with

## derivation

A requirement or scenario at level `pl` or `ps` has no `derives-from`; a parameter this process writes has neither a source anchor (a passage of the source, not the existing design) nor a `derives-from`

## decision-options

A decision in the form of §6 has fewer than two options

## project-wide-options

A project-wide decision has fewer than three options

## decision-consequences

Consequences or confirmation empty

## decision-fields

Another field of §6 missing; an option without its evaluation or evidence anchor

## one-choice

More than one option chosen, or a choice that lists several

## pointer-choice

The choice holds pointer text ("Home:", "see FAD")

## evidence

An evidence anchor `passage:<id>` names no record of the passage index, or `item:<id>` no item

## supersession

Supersession not linked both ways

## draft-cite

An item derives from a draft decision that its `held` does not name

## step-call

At level `ps`: a step calls a method not declared under its module or a function not declared under its PS component, a module or component not in the product tree or not in the flow's scope, or a flow that is no scenario; a wait reads with a method that is no read method; an argument that is no reference. At level `system`: a step's participant is no element or external system of the product tree, its item no requirement, child, decision or open request, its `via` no interface with the participant at one end, or it calls a driver method

## step-register

A step names a register or a raw access

## wait

A wait without deadline or disposition on expiry; a deadline that is no parameter

## method

A driver method, or a function of a developed PS component, not traced to existing items

## hsi-coverage

A register of the HSI of a PS–PL interface is read or written by no driver method of its module (for an interface ended at an instance element, the type element that the instance element is `instance-of`), and no exclusion with its reason, a decision or an issue, states why

## regref

A register reference not found in the register list

## spec-schema

A `spec.yaml` not valid against the `PLM` schema

## spec-trace

A `spec.yaml` field, or an element of a list field, without a trace to an item; a `spec.yaml` identifier mapped to no item

## clock-ref

A reference to an unknown clock domain or reset

## crossing

An interface between two domains not declared synchronous without a crossing; a crossing held at no element, or resting on an item that is no decision or requirement

## modes

A transition from or to an undeclared state; a state declared twice

## budget

Allocations over the limit for a variant; an allocation to no element; a limit naming no parameter

## empty-view

A view of §2 has no content for the thread; reported by the view generator

## fact-stated-twice

A hand-written sentence, in the text of a model item or in Markdown, restates a number with its unit, the value of a parameter, or a register attribute the register list holds

## specification-marks

A `spec.yaml` renders a requirement held by an open issue, or with a TBD, without its mark, or omits the context items of the module or, for a module with instance elements, its instances section: until the `PLM` schema holds these marks and the section (§14), it reports their absence and does not fail. It fails when a `spec.yaml` omits the range of a parameter that has one, or renders a requirement of `basis: placed`, or one that reaches no system item and is held by an open issue, or, while the instances section is left out, when the ends of the instance elements of a module differ in their interfaces, port signals or clocks (§2)

## selection-coverage

A piece of the thread's selection of the existing design has no outcome

## doubt-form

A doubt in the doubts file of a gate not yet answered lacks its question, two options, its recommendation or its reason, holds a part cut short, or names an item it changes that the last assembly does not hold, unless the gate marked it lacking (§9, "shown as lacking it"; reported as information)

## ledger-coverage

A passage record of the thread's units, or a ruling on them, has no outcome in the design-statement ledger, or more than one

## approval-record

An item is `approved` without the project authority's answer in an answers file
