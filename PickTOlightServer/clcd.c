#include "pic_specific.h"
#include "clcd.h"

/* Software delay helper for HD44780 LCD timing */
static void clcd_delay(unsigned int count)
{
	while (count--)
	{
		for (volatile unsigned char j = 0; j < 60; j++)
		{
			;
		}
	}
}

void clcd_write(unsigned char byte, unsigned char control_bit)
{
	unsigned char rs_level = (control_bit != 0) ? 1U : 0U;

	/* Drive RS on both Port C (Emertxe: RC1) and Port E (PICGenios: RE2) */
	CLCD_RS = rs_level;
	CLCD_RS_ALT = rs_level;

	/* Write mode (RW low on RC0) */
	CLCD_RW = LO;

	/* Place 8-bit data on PORTD latch */
	CLCD_PORT = byte;

	/* Pulse Enable on both Port C (RC2) and Port E (RE1) */
	CLCD_EN = HI;
	CLCD_EN_ALT = HI;
	for (volatile unsigned char d = 0; d < 30; d++)
	{
		;
	}
	CLCD_EN = LO;
	CLCD_EN_ALT = LO;

	/* Execution delay for HD44780 controller */
	clcd_delay(3);
}

void init_clcd(void)
{
	/* Configure Port A & Port E pins as digital I/O */
	ADCON1 |= 0x0F;

	/* Set PORTD as output for 8-bit LCD data bus */
	TRISD = 0x00;

	/* Set RC0..RC2 (Emertxe) and RE0..RE2 (PICGenios) as outputs */
	TRISC &= 0xF8;
	TRISE &= 0xF8;

	/* Initialize control lines low */
	CLCD_RS = LO;
	CLCD_RS_ALT = LO;
	CLCD_RW = LO;
	CLCD_EN = LO;
	CLCD_EN_ALT = LO;

	/* Power-on stabilization delay (~40 ms) */
	clcd_delay(50);

	/* HD44780 8-bit initialization sequence */
	TWO_LINE_5x7_MATRIX_8_BIT;
	clcd_delay(10);
	TWO_LINE_5x7_MATRIX_8_BIT;
	clcd_delay(5);
	TWO_LINE_5x7_MATRIX_8_BIT;
	clcd_delay(5);

	DISP_ON_AND_CURSOR_OFF;
	clcd_delay(5);
	CLEAR_DISP_SCREEN;
	clcd_delay(10);
	CURSOR_HOME;
	clcd_delay(10);
}

void clcd_print(const char *data, unsigned char addr)
{
	clcd_write(addr, INSTRUCTION_COMMAND);
	while (*data != '\0')
	{
		clcd_write((unsigned char)(*data++), DATA_COMMAND);
	}
}
