#ifndef PIC_SPECIFIC_H
#define PIC_SPECIFIC_H

#include <xc.h>

#define _XTAL_FREQ 20000000UL

/* High-Speed Crystal Oscillator (HS) required for 20 MHz crystal */
#pragma config OSC    = HS
#pragma config WDT    = OFF
#pragma config BOREN  = OFF
#pragma config PBADEN = OFF
#pragma config LVP    = OFF

/*
 * Board target selection:
 *   Default (no macro): Emertxe PIC18F4580 Pick-to-Light board (docs/pick-to-light.pdf)
 *     - 7-Segment data on PORTD (b,a,f,g,dp,c,d,e), digit select on RA0..RA3
 *     - Keypad on RC0 (INC), RC1 (CF/DEC), RC2 (ACK); MODE on RB0/INT0
 *     - CAN on RB2 (CANTX), RB3 (CANRX)
 *
 *   Define BOARD_PICGENIOS (e.g. -DBOARD_PICGENIOS) for PICSimLab PICGenios simulation:
 *     - 7-Segment data on PORTD (a,b,c,d,e,f,g,dp), digit select on RA2..RA5
 *     - Push buttons RB0 (MODE), RB1 (INC), RB2 (CF/DEC), RB3 (ACK)
 */

/* Use LATx registers for outputs to prevent Read-Modify-Write (RMW) hazards */
#define SSD_DATA_PORT LATD
#define SSD_CNT_PORT  LATA

#define KEY_PORT      PORTC
#define LED1          LATBbits.LATB7
#define LED1_DIR      TRISBbits.TRISB7

#endif
