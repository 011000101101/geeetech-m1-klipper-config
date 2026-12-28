#!/usr/bin/env python3
"""Exercise the cross-built command handlers in Unicorn, without a printer."""
import struct
import sys
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

CMD, DATA = 0x6001fffe, 0x60020000
C, D, E = 0x40011000, 0x40011400, 0x40011800
TIMER = 0xe0001004
ARGS, BUFFER = 0x20008000, 0x20008100
RETURN = 0x08000000


def exercise(path, panel, coupled=False, replay=None):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in [(RETURN, 0x80000), (0x20000000, 0x10000),
                       (0x40010000, 0x12000), (0x6001f000, 0x2000),
                       (0xa0000000, 0x1000), (0xe0001000, 0x1000)]:
        cpu.mem_map(base, size)
    with open(path, 'rb') as f:
        elf = ELFFile(f)
        for seg in elf.iter_segments():
            if seg['p_type'] == 'PT_LOAD' and seg['p_filesz']:
                cpu.mem_write(seg['p_vaddr'], seg.data())
        symbols = {s.name.split('.')[0]: s['st_value'] & ~1
                   for s in elf.get_section_by_name('.symtab').iter_symbols()}

    def word(addr):
        return int.from_bytes(cpu.mem_read(addr, 4), 'little')

    events = []
    response = iter([0, 0, panel >> 8, panel & 255])

    def read(cpu, access, addr, size, value, user):
        if addr == TIMER:
            cpu.mem_write(addr, struct.pack('<I', word(addr) + 100))
        elif addr == DATA:
            cpu.mem_write(addr, struct.pack('<H', next(response)))

    def write(cpu, access, addr, size, value, user):
        if addr in (C + 16, D + 16, E + 16):
            # Keep the independent pull selections separate from IDR.
            odr = (word(addr - 4) | (value & 65535)) & ~(value >> 16)
            cpu.mem_write(addr - 4, struct.pack('<I', odr))
            v = odr
            if coupled and addr == E + 16:
                v = odr | 0x180 if odr & 0x180 else odr
            cpu.mem_write(addr - 8, struct.pack('<I', v))
        elif addr in (CMD, DATA):
            assert size == 2
            events.append((addr, value))

    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)

    def call(command, *args):
        cpu.mem_write(ARGS, struct.pack('<%dI' % len(args), *args))
        cpu.reg_write(UC_ARM_REG_R0, ARGS)
        cpu.reg_write(UC_ARM_REG_SP, 0x2000fff0)
        cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        end = symbols['command_sendf'] if command == 'setup' else RETURN
        cpu.emu_start(symbols['command_m1_' + command] | 1, end, count=100000)
        assert cpu.reg_read(UC_ARM_REG_PC) == end
        return cpu.reg_read(UC_ARM_REG_R1), cpu.reg_read(UC_ARM_REG_R2)

    faults, _ = call('setup', 0)
    if coupled:
        assert faults == 0x30
        assert word(E) >> 28 == 4 and word(E + 4) & 15 == 4
        assert word(0xa0000000) == 0
    else:
        assert not faults
        assert word(0xa0000000) == 0x1011 and word(0xa0000004) == 0xf0f
        assert call('setup', 1) == (0, 0) and not word(C + 8) & 64
        assert call('setup', 2) == (0, 0) and word(C + 8) & 64
        assert call('setup', 3) == (0, panel)
        assert events == [(CMD, 4)]
        events.clear()
        if panel in (0x9306, 0x9307):
            assert not word(D + 8) & 128
            assert call('setup', 4) == (0, 0) and not word(C + 8) & 64
            assert call('setup', 5) == (0, 0) and word(C + 8) & 64
        else:
            assert word(D + 8) & 128
            assert word(E + 4) == 0x44444444
    if replay:
        return replay(cpu, call, events)
    cpu.mem_write(BUFFER, bytes(1 << i for i in range(8)))
    call('write', 0x36, 1, BUFFER)
    call('tile', 15, 7, 0, 8, BUFFER)
    call('light', 1)
    if coupled or panel not in (0x9306, 0x9307):
        assert not events and not word(D + 8) & 8192
    else:
        assert word(D + 8) & 8192
        assert events[:2] == [(CMD, 0x36), (DATA, 1)]
        assert [v for a, v in events[2:13]] == [
            0x2a, 1, 30, 1, 63, 0x2b, 0, 210, 0, 239, 0x2c]
        assert len(events[13:]) == 34 * 30
        for i, event in enumerate(events[13:]):
            y, x = divmod(i, 34)
            on = x < 18 and y < 24 and (x * 4 + 1) // 9 == y // 3
            assert event == (DATA, 65535 if on else 0x0883), (x, y, event)
        events.clear()
        for args in [(16, 0, 8), (0, 8, 8), (0, 0, 7)]:
            call('tile', args[0], args[1], 0, args[2], BUFFER)
        assert not events
    print('PASS panel=%#x coupled=%s' % (panel, coupled))


def commands(build, stream):
    sys.path.insert(0, str(build.parent / "klippy"))
    import msgproto
    parser = msgproto.MessageParser()
    parser.process_identify((build / 'klipper.dict').read_bytes(),
                            decompress=False)
    while stream:
        n = parser.check_packet(stream)
        assert n > 0, 'Invalid Klipper packet'
        packet, stream = stream[:n], stream[n:]
        pos = msgproto.MESSAGE_HEADER_SIZE
        while pos < n - msgproto.MESSAGE_TRAILER_SIZE:
            tag, _ = parser.msgid_parser.parse(packet, pos)
            fmt = parser.messages_by_id[tag]
            params, pos = fmt.parse(packet, pos)
            if fmt.name.startswith('m1_'):
                yield fmt.name[3:], params


def capture(elf, stream, output):
    from PIL import Image
    image = Image.new("RGB", (320, 240))
    tiles = set()

    def replay(cpu, call, events):
        count = 0
        lit = False
        for cmd, params in commands(elf.parent, stream):
            events.clear()
            data = bytes(params.get('data', b''))
            cpu.mem_write(BUFFER, data)
            if cmd == 'write':
                call(cmd, params['reg'], len(data), BUFFER)
                assert events == ([(CMD, params['reg'])]
                                  + [(DATA, v) for v in data])
            elif cmd == 'light':
                assert params['on'] and len(tiles) == count == 128
                call(cmd, 1)
                assert int.from_bytes(cpu.mem_read(D + 8, 4), 'little') & 8192
                lit = True
                image.save(output.with_name(output.stem + '-first.png'))
            elif cmd == 'tile':
                x, page = params['x'], params['page']
                call(cmd, x, page, params['accent'], len(data), BUFFER)
                assert len(events) == 11 + 30 * (34 if x in (0, 15) else 18)
                assert events[::5][:3] == [(CMD, r) for r in (42, 43, 44)]
                assert all(a == DATA for i, (a, v) in enumerate(events)
                           if i not in (0, 5, 10))
                def coordinate(i):
                    return events[i][1] * 256 + events[i+1][1]
                left, right, top, bottom = map(coordinate, (1, 3, 6, 8))
                assert left == (16 + 18*x if x else 0)
                assert right == (33 + 18*x if x < 15 else 319)
                assert (top, bottom) == (30*page, 30*page + 29)
                for i, (addr, value) in enumerate(events[11:]):
                    dy, dx = divmod(i, right - left + 1)
                    sx = left + dx - 16 - x * 18
                    sy = top + dy - (page // 2 * 60 + 6)
                    bit = 0
                    if 0 <= sx < 18 and 0 <= sy < 48:
                        col = (sx * 4 + 1) // 9
                        bit = data[col] >> ((sy // 3) % 8) & 1
                    fg = 0x5efa if params['accent'] else 65535
                    assert value == (fg if bit else 0x0883), (x,page,dx,dy)
                    color = ((value >> 11) * 255 // 31,
                             ((value >> 5) & 63) * 255 // 63,
                             (value & 31) * 255 // 31)
                    image.putpixel((left + dx, top + dy), color)
                tiles.add((x, page))
                count += 1
            else:
                raise ValueError(cmd)
        assert lit
        print('Replayed %d tiles including %d updates' % (count, count - 128))
        image.save(output)

    exercise(elf, 0x9306, replay=replay)


if __name__ == '__main__':
    elf = Path(sys.argv[1]).resolve()
    for panel in (0x9306, 0x9307, 0x8306):
        exercise(elf, panel)
    exercise(elf, 0x9306, coupled=True)
    if len(sys.argv) > 2:
        capture(elf, Path(sys.argv[2]).read_bytes(), Path(sys.argv[3]))
