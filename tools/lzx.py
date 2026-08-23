#!/usr/bin/env python3
"""lzx - dependency-free LZX decompression for Microsoft Cabinet folders.

Cannonballs' own WLD3 payloads are all MSZIP, but other WildTangent titles
(Polar Golfer, per issue #1) ship LZX cabinets, which zlib cannot read.
This is a pure-Python port of libmspack's lzxd.c decoder, so mscab.py stays
a no-install extractor.

Semantics ported from lzxd.c rather than Microsoft's LZX document, because
the document is wrong in ways the reference implementation corrects:

  * The aligned-offset huffman tree comes BEFORE the main/length trees.
  * Uncompressed blocks carry a 24-bit length after the 3 block-type bits.
  * In aligned blocks an extra_bits value of exactly 3 reads only an
    aligned-tree symbol, no verbatim bits.
  * A completely empty length tree is legal (blocks with no long matches).

Stream shape: 16-bit little-endian words consumed MSB-first. Output is
produced in 32 KiB frames; after every frame the bitstream realigns to a
16-bit boundary. One decoder state spans a whole CFFOLDER (the concatenated
CFDATA payloads form one continuous stream), which is why mscab.py hands us
the folder in one piece instead of block by block like MSZIP.

decompress(data, window_bits, out_len) -> bytes
"""
import struct

FRAME_SIZE = 32768
MIN_MATCH = 2
NUM_CHARS = 256
NUM_PRIMARY_LENGTHS = 7
NUM_SECONDARY_LENGTHS = 249

BLOCK_VERBATIM, BLOCK_ALIGNED, BLOCK_UNCOMPRESSED = 1, 2, 3

# Position slots per window size 2^15..2^21. Derived by "first slot whose
# base covers the window", which is why 2MB is 50 slots, not the document's
# 42 (lzxd.c's header comment tells the story).
_POSITION_SLOTS = (30, 32, 34, 36, 38, 42, 50)

_EXTRA_BITS = tuple(0 if i < 4 else min(i // 2 - 1, 17) for i in range(51))

_POSITION_BASE = []
_base = 0
for _i in range(51):
    _POSITION_BASE.append(_base)
    _base += 1 << _EXTRA_BITS[_i]
_POSITION_BASE = tuple(_POSITION_BASE)
del _base, _i


class LzxError(Exception):
    """A malformed LZX stream."""


class _Bits(object):
    """MSB-first reader over a stream of 16-bit little-endian words.

    Reads past the end of input yield zero bits, matching the reference
    decoder, which relies on that for trailing padding.
    """

    def __init__(self, data):
        self.data = data
        self.pos = 0                     # next byte to inject
        self.buf = 0
        self.n = 0                       # bits currently buffered

    def _inject(self):
        d, p = self.data, self.pos
        b0 = d[p] if p < len(d) else 0
        b1 = d[p + 1] if p + 1 < len(d) else 0
        self.pos = p + 2
        self.buf = (self.buf << 16) | (b1 << 8) | b0
        self.n += 16

    def read(self, k):
        while self.n < k:
            self._inject()
        self.n -= k
        v = self.buf >> self.n
        self.buf &= (1 << self.n) - 1
        return v

    def align16(self):
        """Drop bits up to the next 16-bit input boundary (frame end)."""
        if self.n & 15:
            self.n -= self.n & 15
            self.buf &= (1 << self.n) - 1

    def byte_align_discard(self):
        """Uncompressed-block entry: discard 1-16 (not 0-15) bits."""
        if self.n == 0:
            self._inject()
        self.n = 0
        self.buf = 0

    def read_bytes(self, k):
        """Raw bytes, only legal when the bit buffer is empty."""
        if self.pos + k > len(self.data):
            raise LzxError('input underrun reading %d raw bytes' % k)
        out = self.data[self.pos:self.pos + k]
        self.pos += k
        return out

    def skip_byte(self):
        self.pos += 1


def _huff_table(lengths):
    """Code lengths -> {(nbits, code): symbol} canonical huffman map.

    Empty is allowed here; callers that require a non-empty tree check
    themselves (the length tree may legitimately be all zeros).
    """
    table = {}
    if not any(lengths):
        return table
    code = 0
    for bits in range(1, 17):
        for sym, l in enumerate(lengths):
            if l == bits:
                table[(bits, code)] = sym
                code += 1
        code <<= 1
    return table


def _read_sym(bits, table):
    code = 0
    for nbits in range(1, 17):
        code = (code << 1) | bits.read(1)
        sym = table.get((nbits, code))
        if sym is not None:
            return sym
    raise LzxError('no huffman symbol in 16 bits')


def _read_lengths(bits, lens, first, last):
    """Delta-update lens[first:last] via a 20-symbol pretree."""
    pretree = _huff_table([bits.read(4) for _ in range(20)])
    x = first
    while x < last:
        z = _read_sym(bits, pretree)
        if z == 17:                      # run of zeros
            for _ in range(bits.read(4) + 4):
                lens[x] = 0
                x += 1
        elif z == 18:                    # longer run of zeros
            for _ in range(bits.read(5) + 20):
                lens[x] = 0
                x += 1
        elif z == 19:                    # short run of one delta-coded length
            run = bits.read(1) + 4
            z = lens[x] - _read_sym(bits, pretree)
            if z < 0:
                z += 17
            for _ in range(run):
                lens[x] = z
                x += 1
        else:                            # single delta-coded length
            z = lens[x] - z
            if z < 0:
                z += 17
            lens[x] = z
            x += 1


def _e8_untranslate(frame, curpos, filesize):
    """Undo the encoder's x86 CALL absolute-address preprocessing."""
    data = bytearray(frame)
    end = len(data) - 10
    pos = 0
    while pos < end:
        if data[pos] != 0xE8:
            pos += 1
            curpos += 1
            continue
        abs_off = int.from_bytes(data[pos + 1:pos + 5], 'little', signed=True)
        if -curpos <= abs_off < filesize:
            rel = abs_off - curpos if abs_off >= 0 else abs_off + filesize
            data[pos + 1:pos + 5] = (rel & 0xFFFFFFFF).to_bytes(4, 'little')
        pos += 5
        curpos += 5
    return bytes(data)


def decompress(data, window_bits, out_len):
    """One CFFOLDER's concatenated CFDATA payloads -> out_len output bytes."""
    if not 15 <= window_bits <= 21:
        raise LzxError('window bits %d outside CAB LZX range 15-21'
                       % window_bits)
    window_size = 1 << window_bits
    main_syms = NUM_CHARS + (_POSITION_SLOTS[window_bits - 15] << 3)

    window = bytearray(window_size)
    bits = _Bits(data)
    main_len = [0] * main_syms
    length_len = [0] * NUM_SECONDARY_LENGTHS
    main_table = length_table = aligned_table = None
    r0 = r1 = r2 = 1
    header_read = False
    intel_filesize = 0
    intel_started = False
    block_type = 0
    block_length = block_remaining = 0
    window_posn = frame_posn = frame = offset = 0
    out = bytearray()

    while offset < out_len:
        if not header_read:
            # 1 bit: does the stream carry an x86 translation size?
            intel_filesize = 0
            if bits.read(1):
                intel_filesize = (bits.read(16) << 16) | bits.read(16)
            header_read = True

        frame_size = min(FRAME_SIZE, out_len - offset)
        bytes_todo = frame_posn + frame_size - window_posn
        while bytes_todo > 0:
            if block_remaining == 0:
                # an odd-length uncompressed block leaves a pad byte behind
                if block_type == BLOCK_UNCOMPRESSED and (block_length & 1):
                    bits.skip_byte()

                block_type = bits.read(3)
                block_length = (bits.read(16) << 8) | bits.read(8)
                block_remaining = block_length

                if block_type == BLOCK_ALIGNED:
                    aligned_table = _huff_table(
                        [bits.read(3) for _ in range(8)])
                if block_type in (BLOCK_VERBATIM, BLOCK_ALIGNED):
                    _read_lengths(bits, main_len, 0, NUM_CHARS)
                    _read_lengths(bits, main_len, NUM_CHARS, main_syms)
                    main_table = _huff_table(main_len)
                    if not main_table:
                        raise LzxError('empty main tree')
                    if main_len[0xE8]:
                        intel_started = True
                    _read_lengths(bits, length_len, 0,
                                  NUM_SECONDARY_LENGTHS)
                    length_table = _huff_table(length_len)
                elif block_type == BLOCK_UNCOMPRESSED:
                    intel_started = True     # can't rule out E8 bytes
                    bits.byte_align_discard()
                    r0, r1, r2 = struct.unpack('<III', bits.read_bytes(12))
                else:
                    raise LzxError('bad block type %d' % block_type)

            this_run = min(block_remaining, bytes_todo)
            bytes_todo -= this_run
            block_remaining -= this_run

            if block_type == BLOCK_UNCOMPRESSED:
                window[window_posn:window_posn + this_run] = \
                    bits.read_bytes(this_run)
                window_posn += this_run
                continue

            while this_run > 0:
                sym = _read_sym(bits, main_table)
                if sym < NUM_CHARS:
                    window[window_posn] = sym
                    window_posn += 1
                    this_run -= 1
                    continue

                sym -= NUM_CHARS
                match_length = sym & NUM_PRIMARY_LENGTHS
                if match_length == NUM_PRIMARY_LENGTHS:
                    if not length_table:
                        raise LzxError('length symbol needed but tree empty')
                    match_length += _read_sym(bits, length_table)
                match_length += MIN_MATCH

                slot = sym >> 3
                if slot == 0:
                    match_offset = r0
                elif slot == 1:
                    match_offset, r1, r0 = r1, r0, r1
                elif slot == 2:
                    match_offset, r2, r0 = r2, r0, r2
                else:
                    extra = _EXTRA_BITS[slot] if slot < 36 else 17
                    match_offset = _POSITION_BASE[slot] - 2
                    if extra >= 3 and block_type == BLOCK_ALIGNED:
                        if extra > 3:
                            match_offset += bits.read(extra - 3) << 3
                        match_offset += _read_sym(bits, aligned_table)
                    elif extra:
                        match_offset += bits.read(extra)
                    r2, r1, r0 = r1, r0, match_offset

                if window_posn + match_length > window_size:
                    raise LzxError('match runs over window wrap')

                if match_offset > window_posn:
                    # source wraps around the circular window
                    wrap = match_offset - window_posn
                    if wrap > window_size:
                        raise LzxError('match offset beyond window')
                    src = window_size - wrap
                else:
                    src = window_posn - match_offset
                for _ in range(match_length):
                    window[window_posn] = window[src]
                    window_posn += 1
                    src += 1
                    if src == window_size:
                        src = 0
                this_run -= match_length

            # a final match may overrun this_run into the block's remainder
            if this_run < 0:
                if -this_run > block_remaining:
                    raise LzxError('match overran block by %d' % -this_run)
                block_remaining += this_run

        if window_posn - frame_posn != frame_size:
            raise LzxError('frame produced %d bytes, expected %d'
                           % (window_posn - frame_posn, frame_size))

        bits.align16()

        chunk = bytes(window[frame_posn:frame_posn + frame_size])
        if (intel_started and intel_filesize
                and frame < 32768 and frame_size > 10):
            chunk = _e8_untranslate(chunk, offset, intel_filesize)
        out += chunk

        offset += frame_size
        frame_posn += frame_size
        frame += 1
        if window_posn == window_size:
            window_posn = 0
        if frame_posn == window_size:
            frame_posn = 0

    return bytes(out)
