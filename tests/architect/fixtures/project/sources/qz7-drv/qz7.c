/* Invented vendor driver of the QZ-7. */
int qz_init(int ref_div) { return ref_div ? 0 : -1; }   /* returns 0 when the part is configured */
int qz_status(void) { return 1; }                        /* bit 0: PLL locked */
