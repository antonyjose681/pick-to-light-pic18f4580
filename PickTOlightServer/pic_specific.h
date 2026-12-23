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

/* Use LATx registers for outputs to prevent Read-Modify-Write (RMW) hazards */
#define CLCD_PORT     LATD
#define CLCD_EN       LATCbits.LATC2
#define CLCD_RS       LATCbits.LATC1
#define CLCD_RW       LATCbits.LATC0

/* PICGenios board alternate LCD control lines */
#define CLCD_EN_ALT   LATEbits.LATE1
#define CLCD_RS_ALT   LATEbits.LATE2

#define BUZZER        LATEbits.LATE0
#define BUZZER_DIR    TRISEbits.TRISE0

#define LED_PORT      LATB
#define LED7          LATBbits.LATB6
#define LED8          LATBbits.LATB7

#endif
