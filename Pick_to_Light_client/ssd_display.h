#ifndef SSD_DISPLAY_H
#define SSD_DISPLAY_H

#define MAX_SSD_CNT  4U
#define BLANK        0x00U

#ifdef BOARD_PICGENIOS
/*
 * PICSimLab PICGenios 7-Segment mapping (Common Cathode):
 *   RD0=a, RD1=b, RD2=c, RD3=d, RD4=e, RD5=f, RD6=g, RD7=dp
 */
#define SSD_ZERO     0x3FU
#define SSD_ONE      0x06U
#define SSD_TWO      0x5BU
#define SSD_THREE    0x4FU
#define SSD_FOUR     0x66U
#define SSD_FIVE     0x6DU
#define SSD_SIX      0x7DU
#define SSD_SEVEN    0x07U
#define SSD_EIGHT    0x7FU
#define SSD_NINE     0x6FU
#define SSD_DOT      0x80U

#define SSD_CHAR_U   0x3EU
#define SSD_CHAR_HYP 0x40U
#define SSD_CHAR_S   0x6DU
#define SSD_CHAR_t   0x78U
#define SSD_CHAR_n   0x54U
#define SSD_CHAR_I   0x06U
#define SSD_CHAR_d   0x5EU
#else
/*
 * Emertxe Pick-to-Light Board 7-Segment mapping (docs/pick-to-light.pdf):
 *   RD0=b, RD1=a, RD2=f, RD3=g, RD4=dp, RD5=c, RD6=d, RD7=e
 */
#define SSD_ZERO     0xE7U
#define SSD_ONE      0x21U
#define SSD_TWO      0xCBU
#define SSD_THREE    0x6BU
#define SSD_FOUR     0x2DU
#define SSD_FIVE     0x6EU
#define SSD_SIX      0xEEU
#define SSD_SEVEN    0x23U
#define SSD_EIGHT    0xEFU
#define SSD_NINE     0x6FU
#define SSD_DOT      0x10U

#define SSD_CHAR_U   0xE5U
#define SSD_CHAR_HYP 0x08U
#define SSD_CHAR_S   0x6EU
#define SSD_CHAR_t   0xCCU
#define SSD_CHAR_n   0xA8U
#define SSD_CHAR_I   0x21U
#define SSD_CHAR_d   0xE9U
#endif

void init_ssd_control(void);
void display(const unsigned char data[]);

#endif
