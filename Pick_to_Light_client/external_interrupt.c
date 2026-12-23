#include "main.h"
#include "external_interrupt.h"

void init_external_interrupt(void)
{
	/* Configure RB0/INT0 as input (MODE toggle switch) */
	TRISBbits.TRISB0 = 1;

	/* Trigger on falling edge (active-low button press) */
	INTCON2bits.INTEDG0 = 0;
	INTCONbits.INT0IF   = 0;
	INTCONbits.INT0IE   = 1;
}
