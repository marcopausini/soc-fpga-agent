# qgain: module specification (invented for the tests)

## Operation

| Key | Statement | Basis |
|---|---|---|
| QG-1 | y = sat(round(GAIN · x / 2^15)), half to even. | QG-D1 |
| QG-2 | A gap at the input is a gap at the output. | QG-D1 |

## Requirements

| Key | Requirement | Kind | Verification | Basis |
|---|---|---|---|---|
| QG-R1 | The qgain shall scale each sample by GAIN as QG-1. | derived | test | QG-D1 |
| QG-R2 | The qgain shall pass an input gap to its output as a gap. | derived | test | QG-D1 |
| QG-R3 | After rst the qgain shall hold GAIN 0. | derived | test | QG-D1 |
| QG-R4 | The qgain shall have one clock domain for its stream. | derived | inspection | QG-D1 |

The oracle of the arithmetic is the reference model.
