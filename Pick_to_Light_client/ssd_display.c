#include "pic_specific.h"
#include "main.h"
#include "ssd_display.h"

void init_ssd_control(void)
{
	/* Configure Port A pins as digital I/O */
	ADCON1 |= 0x0F;

	/* Set PORTD (segments) and PORTA (digit enables) as outputs */
	TRISD = 0x00;
	TRISA = 0x00;

	/* Blank all digits at startup */
	SSD_DATA_PORT = BLANK;
	SSD_CNT_PORT  = 0x00;
}

void display(const unsigned char data[])
{
	unsigned int wait;
	unsigned char digit;

	for (digit = 0; digit < MAX_SSD_CNT; digit++)
	{
		/* Turn off digit lines first to eliminate ghosting */
		SSD_CNT_PORT = 0x00;

		/* Load segment pattern for active digit */
		SSD_DATA_PORT = data[digit];

		/* Enable corresponding digit line */
#ifdef BOARD_PICGENIOS
		/* PICGenios: DISP1..DISP4 on RA2..RA5 */
		SSD_CNT_PORT = (unsigned char)(0x04U << digit);
#else
		/* Emertxe board: DISP1..DISP4 on RA0..RA3 */
		SSD_CNT_PORT = (unsigned char)(0x01U << digit);
#endif

		for (wait = 400U; wait--; )
		{
			;
		}
	}

	/* Disable digits at end of scan cycle */
	SSD_CNT_PORT = 0x00;
}
