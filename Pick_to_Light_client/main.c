#include "main.h"
#include "digital_keypad.h"
#include "ssd_display.h"
#include "external_interrupt.h"
#include "isr.h"
#include "can.h"
#include "pic_specific.h"

/* Common cathode 7-segment LUTs (automatically matched to board pinout) */
static const unsigned char num[10] = {
	SSD_ZERO, SSD_ONE, SSD_TWO, SSD_THREE, SSD_FOUR,
	SSD_FIVE, SSD_SIX, SSD_SEVEN, SSD_EIGHT, SSD_NINE
};

/* "U-St" (Update Stock) and "n-Id" (Set Node ID) menu banners */
static const unsigned char scr_update_stock[4] = {
	SSD_CHAR_U, SSD_CHAR_HYP, SSD_CHAR_S, SSD_CHAR_t
};
static const unsigned char scr_node_id[4] = {
	SSD_CHAR_n, SSD_CHAR_HYP, SSD_CHAR_I, SSD_CHAR_d
};

static unsigned char ssd[4] = {BLANK, BLANK, BLANK, BLANK};

static unsigned char is_ascii_digit(unsigned char c)
{
	return (c >= '0' && c <= '9') ? 1U : 0U;
}

static unsigned short get_stored_node_id(void)
{
	unsigned short val = 0;

	val += (unsigned short)(read_internal_eeprom(0x04) % 10U) * 1000U;
	val += (unsigned short)(read_internal_eeprom(0x03) % 10U) * 100U;
	val += (unsigned short)(read_internal_eeprom(0x02) % 10U) * 10U;
	val += (unsigned short)(read_internal_eeprom(0x01) % 10U);
	return val;
}

static void save_node_id_to_eeprom(unsigned short id_val)
{
	write_internal_eeprom(0x04, (unsigned char)((id_val / 1000U) % 10U));
	write_internal_eeprom(0x03, (unsigned char)((id_val / 100U) % 10U));
	write_internal_eeprom(0x02, (unsigned char)((id_val / 10U) % 10U));
	write_internal_eeprom(0x01, (unsigned char)(id_val % 10U));
}

static void render_number_on_ssd(unsigned short val)
{
	ssd[0] = num[(val / 1000U) % 10U];
	ssd[1] = num[(val / 100U) % 10U];
	ssd[2] = num[(val / 10U) % 10U];
	ssd[3] = num[val % 10U];
}

static void blank_ssd(void)
{
	ssd[0] = BLANK;
	ssd[1] = BLANK;
	ssd[2] = BLANK;
	ssd[3] = BLANK;
}

static void send_can_node_qty_frame(unsigned short node_id, unsigned short qty)
{
	can_payload[EIDH] = 0x00;
	can_payload[EIDL] = 0x00;
	can_payload[SIDH] = CAN_SIDH_VAL;
	can_payload[SIDL] = CAN_SIDL_VAL;
	can_payload[DLC]  = 0x08;

	can_payload[D0] = (unsigned char)(((node_id / 1000U) % 10U) + '0');
	can_payload[D1] = (unsigned char)(((node_id / 100U) % 10U) + '0');
	can_payload[D2] = (unsigned char)(((node_id / 10U) % 10U) + '0');
	can_payload[D3] = (unsigned char)((node_id % 10U) + '0');

	can_payload[D4] = (unsigned char)(((qty / 1000U) % 10U) + '0');
	can_payload[D5] = (unsigned char)(((qty / 100U) % 10U) + '0');
	can_payload[D6] = (unsigned char)(((qty / 10U) % 10U) + '0');
	can_payload[D7] = (unsigned char)((qty % 10U) + '0');

	can_transmit(can_payload);
}

static void init_config(void)
{
	/* Configure all multiplexed analog pins as digital I/O */
	ADCON1 = 0x0F;

	/* Configure Pick Indicator LED1 (RB7) as output */
	LED1_DIR = 0;
	LED1 = 0;

	/* Initialize peripherals */
	init_external_interrupt();
	init_timer0();
	init_digital_keypad();
	init_can();
	init_ssd_control();

	/* Validate all 4 EEPROM Node ID digits; initialize to "0001" if blank/corrupt */
	if (read_internal_eeprom(0x01) > 9U ||
	    read_internal_eeprom(0x02) > 9U ||
	    read_internal_eeprom(0x03) > 9U ||
	    read_internal_eeprom(0x04) > 9U ||
	    get_stored_node_id() == 0U)
	{
		save_node_id_to_eeprom(1U);
	}

	/* Enable global interrupts once all peripherals and EEPROM are ready */
	INTCONbits.GIE = 1;
}

void main(void)
{
	unsigned char key;
	unsigned char pick_active = 0;
	unsigned short pick_count = 0;
	unsigned short node_id;

	unsigned char cfg_subscreen = 0; /* 0: U-St, 1: n-Id, 2: edit stock, 3: edit node */
	unsigned short edit_stock_val = 0;
	unsigned short edit_node_val = 1;

	init_config();

	while (1)
	{
		key = read_digital_keypad(STATE_CHANGE);

		if (flag)
		{
			/* ========================================================== */
			/*                   CONFIG MODE (flag == 1)                  */
			/* ========================================================== */
			indicator_flag = 0; /* Pause 2 Hz Pick Indicator while configuring */

			if (cfg_subscreen == 0U)
			{
				/* Screen 1: "U-St" (Update Stock to Server) */
				ssd[0] = scr_update_stock[0];
				ssd[1] = scr_update_stock[1];
				ssd[2] = scr_update_stock[2];
				ssd[3] = scr_update_stock[3];

				if (key == SWITCH2)
				{
					/* CF key: toggle to "n-Id" */
					cfg_subscreen = 1U;
				}
				else if (key == SWITCH1)
				{
					/* INC key: enter Update Stock editor (starts at 0000) */
					cfg_subscreen = 2U;
					edit_stock_val = 0U;
					render_number_on_ssd(edit_stock_val);
				}
			}
			else if (cfg_subscreen == 1U)
			{
				/* Screen 2: "n-Id" (Set Node ID) */
				ssd[0] = scr_node_id[0];
				ssd[1] = scr_node_id[1];
				ssd[2] = scr_node_id[2];
				ssd[3] = scr_node_id[3];

				if (key == SWITCH2)
				{
					/* CF key: toggle back to "U-St" */
					cfg_subscreen = 0U;
				}
				else if (key == SWITCH1)
				{
					/* INC key: enter Node ID editor (starts at stored Node ID) */
					cfg_subscreen = 3U;
					edit_node_val = get_stored_node_id();
					render_number_on_ssd(edit_node_val);
				}
			}
			else if (cfg_subscreen == 2U)
			{
				/* Editing Stock Count */
				render_number_on_ssd(edit_stock_val);

				if (key == SWITCH1)
				{
					edit_stock_val = (edit_stock_val < 9999U) ? (edit_stock_val + 1U) : 0U;
				}
				else if (key == SWITCH2)
				{
					edit_stock_val = (edit_stock_val > 0U) ? (edit_stock_val - 1U) : 9999U;
				}
				else if (key == SWITCH3)
				{
					/* ACK key: transmit updated stock to Server & return to Operation Mode */
					node_id = get_stored_node_id();
					send_can_node_qty_frame(node_id, edit_stock_val);
					flag = 0U;
					cfg_subscreen = 0U;
				}
			}
			else if (cfg_subscreen == 3U)
			{
				/* Editing Node ID */
				render_number_on_ssd(edit_node_val);

				if (key == SWITCH1)
				{
					edit_node_val = (edit_node_val < 9999U) ? (edit_node_val + 1U) : 1U;
				}
				else if (key == SWITCH2)
				{
					edit_node_val = (edit_node_val > 1U) ? (edit_node_val - 1U) : 9999U;
				}
				else if (key == SWITCH3)
				{
					/* ACK key: persist Node ID in internal EEPROM & return to Operation Mode */
					save_node_id_to_eeprom(edit_node_val);
					flag = 0U;
					cfg_subscreen = 0U;
				}
			}
		}
		else
		{
			/* ========================================================== */
			/*                 OPERATION MODE (flag == 0)                 */
			/* ========================================================== */
			cfg_subscreen = 0U;

			/* Poll CAN bus for incoming pick orders targeted at this Node ID */
			if (can_receive() && ((can_payload[DLC] & 0x0FU) >= 8U))
			{
				if (is_ascii_digit(can_payload[D0]) &&
				    is_ascii_digit(can_payload[D1]) &&
				    is_ascii_digit(can_payload[D2]) &&
				    is_ascii_digit(can_payload[D3]) &&
				    is_ascii_digit(can_payload[D4]) &&
				    is_ascii_digit(can_payload[D5]) &&
				    is_ascii_digit(can_payload[D6]) &&
				    is_ascii_digit(can_payload[D7]))
				{
					unsigned short rx_node = 0;
					rx_node += (unsigned short)(can_payload[D0] - '0') * 1000U;
					rx_node += (unsigned short)(can_payload[D1] - '0') * 100U;
					rx_node += (unsigned short)(can_payload[D2] - '0') * 10U;
					rx_node += (unsigned short)(can_payload[D3] - '0');

					if (rx_node == get_stored_node_id())
					{
						pick_count  = (unsigned short)(can_payload[D4] - '0') * 1000U;
						pick_count += (unsigned short)(can_payload[D5] - '0') * 100U;
						pick_count += (unsigned short)(can_payload[D6] - '0') * 10U;
						pick_count += (unsigned short)(can_payload[D7] - '0');

						pick_active = 1U;
						indicator_flag = 1U; /* Blink Pick Indicator LED at 2 Hz */
					}
				}
			}

			if (pick_active)
			{
				/* Ensure 2 Hz indicator resumes if returning from Config Mode */
				indicator_flag = 1U;
				render_number_on_ssd(pick_count);

				if (key == SWITCH1)
				{
					/* INC key: increase pick count */
					if (pick_count < 9999U)
					{
						pick_count++;
					}
				}
				else if (key == SWITCH2)
				{
					/* DEC key: decrease pick count */
					if (pick_count > 0U)
					{
						pick_count--;
					}
				}
				else if (key == SWITCH3)
				{
					/* ACK key: transmit confirmed pick count & return to blank idle */
					node_id = get_stored_node_id();
					send_can_node_qty_frame(node_id, pick_count);

					indicator_flag = 0U;
					pick_active = 0U;
					blank_ssd();
				}
			}
			else
			{
				/* Idle state: display blank and indicator OFF */
				indicator_flag = 0U;
				blank_ssd();
			}
		}

		display(ssd);
	}
}
