# <module>: module specification

<!-- Master of the module specification (architecture definition §6). Sections in this order, each
     with ID'd statements in the table forms below; structured data lives in spec.yaml and the
     registers in regs/*.yaml, pointed to by `Data:` lines. One fact, one place: never repeat a
     value that spec.yaml or a register file holds. Prose only for rationale and theory of operation. -->

## Overview

<Two to five sentences: what the module does and where it sits.>

## Context

| Key | Statement | Basis |
|---|---|---|
| <P>-1 | The module owns <...>. | <ids> |
| <P>-2 | Out of scope: <...>. | <ids> |

## Parameters

Data: `spec.yaml#parameters`

## Clock domains

Data: `spec.yaml#clocks`, `spec.yaml#resets`

## Interfaces

Data: `spec.yaml#interfaces`

| Key | Statement | Basis |
|---|---|---|

## Register map

Data: `regs/<module>.yaml`

| Key | Statement | Basis |
|---|---|---|

## Operation

| Key | Statement | Basis |
|---|---|---|

<Theory of operation: short prose, citing keys.>

## Features

| Key | Statement | Basis |
|---|---|---|
| <P>-F1 | <named feature, the anchor of verification testpoints> | <ids> |

## Methods

Data: `spec.yaml#methods`

## Error and status

| Key | Statement | Basis |
|---|---|---|

## Performance

Data: `spec.yaml#budgets`

## Requirements

| Key | Statement | Kind | Verification | Basis |
|---|---|---|---|---|
| <P>-R1 | The <module> shall <...>. | allocated | test | <SYR id> |

Held by an issue: `spec.yaml#held`

## Verification

| Key | Statement | Basis |
|---|---|---|
| <P>-V1 | Acceptance: <criterion>; oracle: <reference or ISS-n>; testplan: <reference or ISS-n>. | <ids> |

## Decisions

Data: `spec.yaml#decisions`
