# Geeetech M1 on Klipper's 16x4 graphic menu.
# SPDX-License-Identifier: GPL-3.0-only
import logging
from . import uc1701
from .m1_init import INIT

PINS = ("PC6 PD13 PD4 PD5 PD7 PD11 PD14 PD15 PD0 PD1 PE7 PE8 PE9 PE10 "
        "PE11 PE12 PE13 PE14 PE15 PD8 PD9 PD10")


class M1Display(uc1701.DisplayBase):
    def __init__(self, config):
        printer = config.get_printer()
        self.printer = printer
        self.reactor = printer.get_reactor()
        self.mcu = printer.lookup_object('mcu')
        pins = printer.lookup_object('pins')
        for pin in PINS.split():
            pins.lookup_pin(pin)
        self.mcu.register_config_callback(self.build_config)
        printer.register_event_handler("klippy:connect", self.start_panel)
        self.config_error = config.error
        super().__init__(self)

    def send(self, *args):
        # DisplayBase requires an IO object. flush() uses tiles directly.
        raise NotImplementedError

    def build_config(self):
        queue = self.mcu.alloc_command_queue()
        self.setup = self.mcu.lookup_query_command(
            'm1_setup step=%c', 'm1_status faults=%u id=%u', cq=queue)
        self.write = self.mcu.lookup_command('m1_write reg=%c data=%*s',
                                             cq=queue)
        self.tile = self.mcu.lookup_command(
            'm1_tile x=%c page=%c accent=%c data=%*s', cq=queue)
        self.light = self.mcu.lookup_command('m1_light on=%c', cq=queue)

    def init(self):
        # Klipper disallows waiting for acknowledgements in klippy:ready.
        pass

    def start_panel(self):
        # Each query is acknowledged before starting the reset delays.
        for step, delay in enumerate((.020, .020, .150, .120, .120, .120)):
            status = self.setup.send([step])
            if self.mcu.is_fileoutput():
                status = {'faults': 0, 'id': 0x9306}
            if status['faults']:
                raise self.config_error(
                    "M1 TFT bus fault %#06x. Disable the display include "
                    "and check the data lines." % status['faults'])
            if step == 3:
                panel = status['id']
                if panel not in INIT:
                    raise self.config_error(
                        "Unknown M1 TFT ID %#x. Disable the display include."
                        % panel)
            self.reactor.pause(self.reactor.monotonic() + delay)
        logging.info("M1 TFT detected %#x", panel)
        for word in INIT[panel].split():
            packet = bytes.fromhex(word)
            self.write.send_wait_ack([packet[0], packet[1:]])
        self.reactor.pause(self.reactor.monotonic() + .150)
        self.write.send([0x29, b''])
        self.first = True
        self.menu_active = False

    def flush(self):
        priority = uc1701.BACKGROUND_PRIORITY_CLOCK
        menu = self.printer.lookup_object("menu", None)
        active = bool(menu and menu.is_running())
        for new, old, page in self.all_framebuffers:
            accent = page in (4, 5) and not active
            repaint = self.first or (page in (4, 5) and active != self.menu_active)
            for x in range(0, 128, 8):
                data = new[x:x+8]
                if repaint or data != old[x:x+8]:
                    self.tile.send([x // 8, page, int(accent), data],
                                   reqclock=priority)
                    old[x:x+8] = data
        self.menu_active = active
        if self.first:
            self.light.send([1], reqclock=priority)
            self.first = False
