// Experimental Geeetech M1, STM32F103VE + 16-bit FSMC.
// SPDX-License-Identifier: GPL-3.0-only
// Source: M1_FM_V1.30, 0x0800b530 (bus), 0x08021178 (reset and ID).
#include "board/gpio.h"
#include "board/misc.h"
#include "command.h"
#include "internal.h"
#include "sched.h"

#define LCD_CMD (*(volatile uint16_t *)0x6001fffe)
#define LCD_DATA (*(volatile uint16_t *)0x60020000)

static const uint8_t data_pins[] = {
    GPIO('D',14), GPIO('D',15), GPIO('D',0), GPIO('D',1),
    GPIO('E',7), GPIO('E',8), GPIO('E',9), GPIO('E',10),
    GPIO('E',11), GPIO('E',12), GPIO('E',13), GPIO('E',14),
    GPIO('E',15), GPIO('D',8), GPIO('D',9), GPIO('D',10)
};
static const uint8_t controls[] = {
    GPIO('D',4), GPIO('D',5), GPIO('D',11), GPIO('D',7)
};
static struct gpio_out reset, light;
static uint8_t phase;

// Every pair of lines gets opposite weak pulls in both directions.
// In particular, never enable push-pull when PE7 and PE8 track together.
static uint16_t
test_bus(void)
{
    uint16_t faults = 0;
    for (int bit = 0; bit < 4; bit++) {
        for (int flip = 0; flip < 2; flip++) {
            for (int i = 0; i < 16; i++)
                gpio_peripheral(data_pins[i], GPIO_INPUT,
                                (((i >> bit) ^ flip) & 1) ? 1 : -1);
            uint32_t end = timer_read_time() + timer_from_us(30);
            while (timer_is_before(timer_read_time(), end))
                ;
            for (int i = 0; i < 16; i++) {
                uint8_t pin = data_pins[i];
                int high = !!(gpio_pin_to_regs(pin)->IDR & GPIO2BIT(pin));
                if (high != (((i >> bit) ^ flip) & 1))
                    faults |= 1 << i;
            }
        }
    }
    for (int i = 0; i < 16; i++)
        gpio_peripheral(data_pins[i], GPIO_INPUT, 0);
    return faults;
}

static void
bus_pin(uint8_t pin)
{
    // Match stock 50 MHz alternate function push-pull (Klipper defaults
    // to 10 MHz). Preserve unrelated pins on the same GPIO port.
    GPIO_TypeDef *p = gpio_pin_to_regs(pin);
    volatile uint32_t *reg = pin & 8 ? &p->CRH : &p->CRL;
    int shift = (pin & 7) * 4;
    *reg = (*reg & ~(15u << shift)) | (11u << shift);
}

static uint16_t
begin(void)
{
    phase = 0;
    light = gpio_out_setup(GPIO('D',13), 0);
    gpio_out_setup(GPIO('D',7), 1);
    reset = gpio_out_setup(GPIO('C',6), 1);
    uint16_t faults = test_bus();
    if (faults)
        return faults;
    RCC->AHBENR |= RCC_AHBENR_FSMCEN;
    (void)RCC->AHBENR;
    FSMC_Bank1->BTCR[0] = 0x1010;
    FSMC_Bank1->BTCR[1] = 0x0f0f;
    FSMC_Bank1->BTCR[0] = 0x1011;
    for (int i = 0; i < 16; i++)
        bus_pin(data_pins[i]);
    for (int i = 0; i < ARRAY_SIZE(controls); i++)
        bus_pin(controls[i]);
    phase = 1;
    return 0;
}

void
command_m1_setup(uint32_t *args)
{
    uint32_t step = args[0], id = 0, faults = 0;
    if (!step)
        faults = begin();
    else if (step == 1 && (phase == 1 || phase == 2)) {
        gpio_out_write(reset, 0);
        phase = 2;
    } else if (step == 2 && (phase == 2 || phase == 3)) {
        gpio_out_write(reset, 1);
        phase = 3;
    } else if (step == 3 && (phase == 3 || phase == 4)) {
        LCD_CMD = 0x04;
        __DSB();
        (void)LCD_DATA;
        for (int i = 0; i < 3; i++)
            id = (id << 8) | (LCD_DATA & 255);
        if (id == 0x9306 || id == 0x9307) {
            // The GC930x-specific stock path holds NE1 low from here.
            gpio_out_setup(GPIO('D',7), 0);
            phase = 4;
        } else {
            gpio_out_setup(GPIO('D',7), 1);
            for (int i = 0; i < 16; i++)
                gpio_peripheral(data_pins[i], GPIO_INPUT, 0);
            phase = 0;
        }
    } else if (step == 4 && (phase == 4 || phase == 5)) {
        gpio_out_write(reset, 0);
        phase = 5;
    } else if (step == 5 && (phase == 5 || phase == 6)) {
        gpio_out_write(reset, 1);
        phase = 6;
    } else
        faults = 0xffff;
    sendf("m1_status faults=%u id=%u", faults, id);
}
DECL_COMMAND(command_m1_setup, "m1_setup step=%c");

void
command_m1_write(uint32_t *args)
{
    if (phase != 6)
        return;
    uint8_t n = args[1], *data = command_decode_ptr(args[2]);
    LCD_CMD = args[0];
    __DSB();
    while (n--) {
        LCD_DATA = *data++;
        __DSB();
    }
}
DECL_COMMAND(command_m1_write, "m1_write reg=%c data=%*s");

static void
window(uint8_t reg, uint16_t start, uint16_t end)
{
    LCD_CMD = reg;
    LCD_DATA = start >> 8;
    LCD_DATA = start & 255;
    LCD_DATA = end >> 8;
    LCD_DATA = end & 255;
}

// A tile is eight vertical bytes from Klipper's 128x64 framebuffer.
// Use a 288x192 active area with a 16px gutter on each side and 6px
// above and below each text row. Edge tiles also clear the gutters.
// Each command is bounded to at most 34x30 pixels, IRQs stay enabled.
#define BACKGROUND 0x0883
#define TEXT 0xffff
#define ACCENT 0x5efa

void
command_m1_tile(uint32_t *args)
{
    uint32_t x = args[0], y = args[1];
    if (phase != 6 || x >= 16 || y >= 8 || args[3] != 8)
        return;
    uint8_t *data = command_decode_ptr(args[4]);
    uint32_t left = 16 + x * 18, top = y * 30;
    window(0x2a, x ? left : 0, x == 15 ? 319 : left + 17);
    window(0x2b, top, top + 29);
    LCD_CMD = 0x2c;
    uint16_t ink = args[2] ? ACCENT : TEXT;
    for (int row = 0; row < 30; row++) {
        int line = row - ((y & 1) ? 0 : 6);
        uint8_t mask = (unsigned)line < 24 ? 1 << (line / 3) : 0;
        if (!x)
            for (int i = 0; i < 16; i++)
                LCD_DATA = BACKGROUND;
        for (int col = 0; col < 8; col += 4) {
            uint16_t a = data[col] & mask ? ink : BACKGROUND;
            uint16_t b = data[col + 1] & mask ? ink : BACKGROUND;
            uint16_t c = data[col + 2] & mask ? ink : BACKGROUND;
            uint16_t d = data[col + 3] & mask ? ink : BACKGROUND;
            LCD_DATA = a;
            LCD_DATA = a;
            LCD_DATA = b;
            LCD_DATA = b;
            LCD_DATA = b;
            LCD_DATA = c;
            LCD_DATA = c;
            LCD_DATA = d;
            LCD_DATA = d;
        }
        if (x == 15)
            for (int i = 0; i < 16; i++)
                LCD_DATA = BACKGROUND;
    }
    __DSB();
}
DECL_COMMAND(command_m1_tile, "m1_tile x=%c page=%c accent=%c data=%*s");

void
command_m1_light(uint32_t *args)
{
    if (phase == 6)
        gpio_out_write(light, !!args[0]);
}
DECL_COMMAND(command_m1_light, "m1_light on=%c");

void
m1_shutdown(void)
{
    if (light.regs)
        gpio_out_write(light, 0);
    phase = 0;
}
DECL_SHUTDOWN(m1_shutdown);
