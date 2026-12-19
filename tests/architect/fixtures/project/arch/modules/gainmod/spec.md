# gainmod: module specification

## Overview

Sets the gain of the signal path.

## Context

| Key | Statement | Basis |
|---|---|---|
| G-1 | Below the logic firmware; wraps the filter IP. | RQ0012 |

## Parameters

Data: `spec.yaml#parameters`

## Clock domains

Data: `spec.yaml#clocks`, `spec.yaml#resets`

## Interfaces

Data: `spec.yaml#interfaces`

## Register map

Data: `regs/gainmod.yaml`

| Key | Statement | Basis |
|---|---|---|
| G-2 | GAIN resets to 0. | G-R1 |

## Operation

| Key | Statement | Basis |
|---|---|---|
| G-3 | The gain applies on the next sample. | G-R1 |

## Features

| Key | Statement | Basis |
|---|---|---|
| G-F1 | Gain and filter. | G-R1 |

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
| G-R1 | The gain module shall set the gain of the signal path on a call. | allocated | test | RQ0012 |
| G-R2 | The gain module shall filter with the taps of its parameter. | allocated | test | RQ0003 |

## Verification

| Key | Statement | Basis |
|---|---|---|
| G-V1 | Acceptance: the gain and taps read back. | G-R1 |

## Decisions

Data: `spec.yaml#decisions`
