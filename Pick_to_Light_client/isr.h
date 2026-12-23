#ifndef ISR_H
#define ISR_H

#include <xc.h>

extern volatile unsigned char flag;
extern volatile unsigned char indicator_flag;

void init_timer0(void);

#endif
