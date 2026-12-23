#ifndef CAN_H
#define CAN_H

/* ECAN Mode 2 FIFO flag macros */
#define F_ECAN_MODE2_FP  (CANCON & 0x0F)
#define F_ECANFIFO_0     RXB0CONbits.RXFUL
#define F_ECANFIFO_1     RXB1CONbits.RXFUL
#define F_ECANFIFO_2     B0CONbits.RXFUL
#define F_ECANFIFO_3     B1CONbits.RXFUL
#define F_ECANFIFO_4     B2CONbits.RXFUL
#define F_ECANFIFO_5     B3CONbits.RXFUL
#define F_ECANFIFO_6     B4CONbits.RXFUL
#define F_ECANFIFO_7     B5CONbits.RXFUL

/* Standard 11-bit CAN Identifier 0x35E (0110 1011 110b) */
#define CAN_STD_ID       0x35EU
#define CAN_SIDH_VAL     0x6BU
#define CAN_SIDL_VAL     0xC0U

/* Payload array indices */
#define EIDH             0
#define EIDL             1
#define SIDH             2
#define SIDL             3
#define DLC              4
#define D0               5
#define D1               6
#define D2               7
#define D3               8
#define D4               9
#define D5               10
#define D6               11
#define D7               12

/* Global CAN payload buffer */
extern unsigned char can_payload[13];

/* Function prototypes */
void init_can(void);
unsigned char can_receive(void);
void can_transmit(const unsigned char payload[]);

#endif
