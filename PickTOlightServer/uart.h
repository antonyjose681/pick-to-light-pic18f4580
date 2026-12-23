#ifndef UART_H
#define UART_H

#define RX_PIN  TRISCbits.TRISC7
#define TX_PIN  TRISCbits.TRISC6

void init_uart(void);
void putch(unsigned char byte);
int puts(const char *s);
unsigned char uart_data_ready(void);
unsigned char getch(void);

#endif
