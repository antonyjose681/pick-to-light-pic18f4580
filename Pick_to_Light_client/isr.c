#include "main.h"
#include "isr.h"
#include "pic_specific.h"

volatile unsigned char flag = 0;
volatile unsigned char indicator_flag = 0;
static volatile unsigned char mode_debounce = 0;

void init_timer0(void)
{
	/* T0CON: Timer0 ON, 16-bit, internal Fosc/4 (5 MHz), 1:256 prescaler */
	T0CON = 0x87;

	/*
	 * Preload for exact 250 ms interrupt @ 20 MHz (51.2 us/tick):
	 *   250,000 us / 51.2 us = 4,882.81 -> 4,883 ticks
	 *   65,536 - 4,883 = 60,653 = 0xECD5
	 */
	TMR0H = 0xEC;
	TMR0L = 0xD5;

	INTCONbits.TMR0IF = 0;
	INTCONbits.TMR0IE = 1;
	INTCONbits.PEIE   = 1;
}

void __interrupt() isr(void)
{
	/* External Interrupt INT0 (RB0 - MODE Key) with 250 ms debounce guard */
	if (INTCONbits.INT0IF)
	{
		if (mode_debounce == 0U)
		{
			flag = (flag == 0U) ? 1U : 0U;
			mode_debounce = 1U;
		}
		INTCONbits.INT0IF = 0;
	}

	/* Timer0 250 ms periodic interrupt -> 2 Hz Pick Indicator LED blink */
	if (INTCONbits.TMR0IF)
	{
		TMR0H = 0xEC;
		TMR0L = 0xD5;

		if (mode_debounce > 0U)
		{
			mode_debounce--;
		}

		if (indicator_flag)
		{
			LED1 = !LED1;
		}
		else
		{
			LED1 = 0;
		}

		INTCONbits.TMR0IF = 0;
	}
}
