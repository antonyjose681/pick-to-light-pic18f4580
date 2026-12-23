#ifndef DIGITAL_KEYPAD_H
#define DIGITAL_KEYPAD_H

#define LEVEL         0U
#define STATE_CHANGE  1U

/* Active-low keypad codes on RC0 (SW15/INC), RC1 (SW16/CF-DEC), RC2 (SW17/ACK) */
#define INPUT_PINS    0x07U
#define ALL_RELEASED  0x07U
#define SWITCH1       0x06U /* RC0 low: INC */
#define SWITCH2       0x05U /* RC1 low: CF / DEC */
#define SWITCH3       0x03U /* RC2 low: ACK */
#define NO_KEY        0xFFU

void init_digital_keypad(void);
unsigned char read_digital_keypad(unsigned char detection_type);

#endif
