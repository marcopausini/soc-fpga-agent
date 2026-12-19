<!-- b:0001 p:1 -->
# QZ-7 data sheet (invented)
<!-- b:0002 p:2 -->
The QZ-7 is made of one logic core. Pins: REF_IN, reference clock input, 10 MHz to 100 MHz; OUT_CLK, core clock output, 100 MHz to 500 MHz; TICK, synchronization output at 1 Hz derived from REF_IN; CFG, serial configuration port.
<!-- b:0003 p:3 -->
The reference feeds the PLL; the PLL feeds the output divider, which drives OUT_CLK. The reference divider takes 1, 2 or 4.
<!-- b:0004 p:4-5 -->
States: OFF after power-up; CONFIGURED after qz_init; LOCKED when the PLL lock bit is set. The PLL lock bit reads 1 when locked.
<!-- b:0005 p:6 -->
Latency: 12 ns in normal mode, 8 ns in fast mode. Jitter: not stated.
<!-- b:0006 p:7 -->
The core clock input of the logic core takes 50 MHz to 450 MHz; the core starts idle and takes a gain mode lo or hi.
