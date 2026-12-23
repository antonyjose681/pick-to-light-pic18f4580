#include "main.h"
#include "can.h"
#include "clcd.h"

static char rx_order_buf[9] = {'\0'};
static unsigned char rx_idx = 0;

/* Approximate 1 ms blocking delay @ 20 MHz */
static void delay_ms(unsigned short factor)
{
	unsigned short i, j;

	for (i = 0; i < factor; i++)
	{
		for (j = 500; j--; )
		{
			;
		}
	}
}

static void init_config(void)
{
	/* Initialize 16x2 Character LCD */
	init_clcd();

	/* Initialize ECAN (250 kbps) and UART (115200 baud) */
	init_can();
	init_uart();

	/* Configure buzzer output pin RE0 */
	BUZZER_DIR = 0;
	BUZZER = 0;

	clcd_print("PICK TO LIGHT   ", LINE1(0));
	clcd_print("Server Ready    ", LINE2(0));
}

static void print_prompt(void)
{
	puts("\r\n========================================\r\n");
	puts("   PICK TO LIGHT - ORDER DISPATCH       \r\n");
	puts("========================================\r\n");
	puts("Send 8 digits [NodeID(4)][Qty(4)] e.g. 00010015:\r\n> ");
}

static void format_bin_qty_line(char line[17], const char nid[4], const char qty[4])
{
	/* Exact 16-column format: "Bin:XXXX Q:YYYY " */
	line[0]  = 'B';
	line[1]  = 'i';
	line[2]  = 'n';
	line[3]  = ':';
	line[4]  = nid[0];
	line[5]  = nid[1];
	line[6]  = nid[2];
	line[7]  = nid[3];
	line[8]  = ' ';
	line[9]  = 'Q';
	line[10] = ':';
	line[11] = qty[0];
	line[12] = qty[1];
	line[13] = qty[2];
	line[14] = qty[3];
	line[15] = ' ';
	line[16] = '\0';
}

static void dispatch_order_frame(void)
{
	unsigned char i;
	char lcd_line2[17];

	can_payload[EIDH] = 0x00;
	can_payload[EIDL] = 0x00;
	can_payload[SIDH] = CAN_SIDH_VAL;
	can_payload[SIDL] = CAN_SIDL_VAL;
	can_payload[DLC]  = 0x08;

	for (i = 0; i < 8; i++)
	{
		can_payload[D0 + i] = (unsigned char)rx_order_buf[i];
	}

	can_transmit(can_payload);

	format_bin_qty_line(lcd_line2, &rx_order_buf[0], &rx_order_buf[4]);
	clcd_print("Dispatched:     ", LINE1(0));
	clcd_print(lcd_line2, LINE2(0));

	puts("\r\n[CAN] Order Dispatched -> Bin ");
	putch((unsigned char)rx_order_buf[0]);
	putch((unsigned char)rx_order_buf[1]);
	putch((unsigned char)rx_order_buf[2]);
	putch((unsigned char)rx_order_buf[3]);
	puts(" | Qty ");
	putch((unsigned char)rx_order_buf[4]);
	putch((unsigned char)rx_order_buf[5]);
	putch((unsigned char)rx_order_buf[6]);
	putch((unsigned char)rx_order_buf[7]);
	puts("\r\n> ");
}

static void poll_uart_orders(void)
{
	unsigned char ch;

	if (!uart_data_ready())
	{
		return;
	}

	ch = getch();

	/* Support backspace when typing manually in a serial terminal */
	if ((ch == '\b' || ch == 0x7F) && rx_idx > 0)
	{
		rx_idx--;
		puts("\b \b");
		return;
	}

	/* Ignore CR/LF/whitespace separators cleanly */
	if (ch == '\r' || ch == '\n' || ch == ' ' || ch == '\t')
	{
		return;
	}

	/* Accept only ASCII decimal digits '0'..'9' */
	if (ch >= '0' && ch <= '9')
	{
		rx_order_buf[rx_idx++] = (char)ch;
		putch(ch);

		if (rx_idx == 8)
		{
			rx_order_buf[8] = '\0';
			rx_idx = 0;
			dispatch_order_frame();
		}
	}
}

static void poll_can_confirmations(void)
{
	unsigned char i;
	char nid[5];
	char qty[5];
	char lcd_line2[17];

	if (!can_receive())
	{
		return;
	}

	if ((can_payload[DLC] & 0x0FU) < 8U)
	{
		return;
	}

	for (i = 0; i < 4; i++)
	{
		nid[i] = (char)can_payload[D0 + i];
		qty[i] = (char)can_payload[D4 + i];
	}
	nid[4] = '\0';
	qty[4] = '\0';

	puts("\r\n****************************************\r\n");
	puts(" >>> PICK CONFIRMED BY OPERATOR! <<<    \r\n");
	puts(" Bin Node ID : ");
	puts(nid);
	puts("\r\n Picked Qty  : ");
	puts(qty);
	puts("\r\n****************************************\r\n> ");

	/* Audible 150 ms beep on confirmation */
	BUZZER = 1;
	delay_ms(150);
	BUZZER = 0;

	/* Update 16x2 LCD cleanly without column overflow */
	format_bin_qty_line(lcd_line2, nid, qty);
	clcd_print("Pick Confirmed! ", LINE1(0));
	clcd_print(lcd_line2, LINE2(0));
}

void main(void)
{
	init_config();

	puts("\r\n========================================\r\n");
	puts("      PICK TO LIGHT SERVER READY        \r\n");
	puts("========================================\r\n");
	print_prompt();

	while (1)
	{
		poll_uart_orders();
		poll_can_confirmations();
	}
}
