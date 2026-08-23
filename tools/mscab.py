#!/usr/bin/env python3
"""mscab - dependency-free Microsoft Cabinet (MSCF) extraction.

Cannonballs' WLD3 payloads are single-file MSZIP cabinets, and MSZIP is
just raw DEFLATE, so the standard library's zlib is enough. Other
WildTangent titles use LZX cabinets (Polar Golfer, issue #1); those are
handled by the pure-Python decoder in lzx.py. Together they replace the
external patool + cabextract dependency that pywttools/wtextract.py
reaches for; container.py patches this in.

That old path was broken on any machine without file(1) on PATH, regardless
of which extractor was installed: wtextract writes the cabinet to a
tempfile.NamedTemporaryFile() with no suffix, so with no file(1) to shell out
to, patool guesses the MIME type from the (absent) extension, raises
"unknown archive format", and emits the still-compressed bytes. Callers then
see a payload starting with 4d534346 ('MSCF') where a mesh should be and
report the file as containing no geometry.

Layout (MS-CAB, all little-endian):

  CFHEADER  'MSCF', u32 reserved1, u32 cbCabinet, u32 reserved2,
            u32 coffFiles, u32 reserved3, u8 verMinor, u8 verMajor,
            u16 cFolders, u16 cFiles, u16 flags, u16 setID, u16 iCabinet
            (36B); then if flags & RESERVE_PRESENT a u16 cbCFHeader +
            u8 cbCFFolder + u8 cbCFData + cbCFHeader reserve bytes; then a
            NUL-terminated cabinet/disk name pair per PREV/NEXT flag.
  CFFOLDER  u32 coffCabStart, u16 cCFData, u16 typeCompress, + cbCFFolder
            reserve bytes. Compression is typeCompress & 0xf.
  CFFILE    u32 cbFile, u32 uoffFolderStart, u16 iFolder, u16 date,
            u16 time, u16 attribs, then a NUL-terminated name.
  CFDATA    u32 csum, u16 cbData, u16 cbUncomp, + cbCFData reserve bytes,
            then cbData compressed bytes.

A folder's uncompressed stream is its CFDATA blocks concatenated; each file
is the [uoffFolderStart, +cbFile) slice of its folder's stream. An MSZIP
block is 'CK' followed by a raw DEFLATE stream whose preset dictionary is
the previous block's trailing 32 KiB of output: MSZIP restarts DEFLATE every
block but carries the history window across them.

Usage:
  python3 tools/mscab.py file.cab            # list members
  python3 tools/mscab.py file.cab -o outdir  # extract them
"""
import os
import struct
import sys
import zlib

MSCF = b'MSCF'

_PREV_CABINET = 0x0001
_NEXT_CABINET = 0x0002
_RESERVE_PRESENT = 0x0004
_NAME_IS_UTF = 0x80                      # CFFILE attribs bit

_MSZIP_WINDOW = 32768                    # DEFLATE history carried per block

COMP_NONE, COMP_MSZIP, COMP_QUANTUM, COMP_LZX = 0, 1, 2, 3
_COMP_NAMES = {COMP_NONE: 'store', COMP_MSZIP: 'MSZIP',
               COMP_QUANTUM: 'Quantum', COMP_LZX: 'LZX'}


class CabError(Exception):
    """A malformed cabinet, or one we can't decompress."""


def _cstr(data, off):
    """Read a NUL-terminated string; return (bytes, offset past the NUL)."""
    end = data.find(b'\0', off)
    if end < 0:
        raise CabError('unterminated string at offset %d' % off)
    return data[off:end], end + 1


# ---------------------------------------------------------------------------
# parse
# ---------------------------------------------------------------------------
def _parse(data):
    """MSCF bytes -> (folders, files, cb_data_reserve)."""
    if data[:4] != MSCF:
        raise CabError('not a cabinet: magic %s' % bytes(data[:4]).hex())
    if len(data) < 36:
        raise CabError('truncated cabinet header (%d bytes)' % len(data))

    coff_files, = struct.unpack_from('<I', data, 16)
    n_folders, n_files, flags = struct.unpack_from('<HHH', data, 26)

    off = 36
    cb_folder_reserve = cb_data_reserve = 0
    if flags & _RESERVE_PRESENT:
        cb_header_reserve, cb_folder_reserve, cb_data_reserve = \
            struct.unpack_from('<HBB', data, off)
        off += 4 + cb_header_reserve
    if flags & _PREV_CABINET:                # szCabinetPrev, szDiskPrev
        _, off = _cstr(data, off)
        _, off = _cstr(data, off)
    if flags & _NEXT_CABINET:                # szCabinetNext, szDiskNext
        _, off = _cstr(data, off)
        _, off = _cstr(data, off)

    folders = []
    for _ in range(n_folders):
        coff_start, n_blocks, comp = struct.unpack_from('<IHH', data, off)
        off += 8 + cb_folder_reserve
        folders.append({'off': coff_start, 'blocks': n_blocks,
                        'comp': comp & 0x0f,
                        # LZX keeps its window size in bits 8-12
                        'lzx_window': (comp >> 8) & 0x1f})

    files = []
    off = coff_files
    for _ in range(n_files):
        size, folder_off, i_folder, _date, _time, attribs = \
            struct.unpack_from('<IIHHHH', data, off)
        raw_name, off = _cstr(data, off + 16)
        name = raw_name.decode('utf-8' if attribs & _NAME_IS_UTF else 'cp1252',
                               'replace')
        files.append({'name': name, 'size': size, 'off': folder_off,
                      'folder': i_folder})
    return folders, files, cb_data_reserve


# ---------------------------------------------------------------------------
# decompress
# ---------------------------------------------------------------------------
def _blocks(data, folder, cb_data_reserve):
    """Yield (compressed bytes, uncompressed size) per CFDATA in a folder."""
    off = folder['off']
    for i in range(folder['blocks']):
        if off + 8 + cb_data_reserve > len(data):
            raise CabError('CFDATA %d runs past end of cabinet' % i)
        cb_data, cb_uncomp = struct.unpack_from('<HH', data, off + 4)
        start = off + 8 + cb_data_reserve    # skip the u32 csum + sizes
        yield data[start:start + cb_data], cb_uncomp
        off = start + cb_data


def _inflate_lzx_folder(data, folder, cb_data_reserve):
    """LZX folders decode as ONE continuous stream, not block by block:
    the encoder's window and huffman state span CFDATA boundaries, so hand
    lzx.py the concatenated compressed payloads and the total size."""
    try:
        import lzx
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import lzx
    blocks = list(_blocks(data, folder, cb_data_reserve))
    packed = b''.join(bytes(blk) for blk, _ in blocks)
    out_len = sum(cb_uncomp for _, cb_uncomp in blocks)
    try:
        return lzx.decompress(packed, folder['lzx_window'], out_len)
    except lzx.LzxError as e:
        raise CabError('LZX folder failed to decompress: %s' % e) from e


def _inflate_folder(data, folder, cb_data_reserve):
    """Concatenated uncompressed stream of one CFFOLDER."""
    comp = folder['comp']
    if comp == COMP_LZX:
        return _inflate_lzx_folder(data, folder, cb_data_reserve)
    if comp not in (COMP_NONE, COMP_MSZIP):
        raise CabError(
            '%s-compressed cabinet: only store, MSZIP and LZX are '
            'supported. Please open an issue and attach the file.'
            % _COMP_NAMES.get(comp, 'type %d' % comp))
    out = bytearray()
    for i, (blk, cb_uncomp) in enumerate(_blocks(data, folder,
                                                 cb_data_reserve)):
        if comp == COMP_NONE:
            chunk = blk
        else:
            if blk[:2] != b'CK':
                raise CabError('MSZIP block %d lacks the CK signature (%s)'
                               % (i, bytes(blk[:2]).hex()))
            # DEFLATE restarts each block, seeded with the previous output
            zd = zlib.decompressobj(-zlib.MAX_WBITS,
                                    zdict=bytes(out[-_MSZIP_WINDOW:]))
            chunk = zd.decompress(bytes(blk[2:])) + zd.flush()
        if len(chunk) != cb_uncomp:
            raise CabError('block %d gave %d bytes, header says %d'
                           % (i, len(chunk), cb_uncomp))
        out += chunk
    return bytes(out)


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------
def extract(data):
    """MSCF bytes -> [(name, contents), ...] in cabinet order."""
    folders, files, cb_data_reserve = _parse(data)
    streams = {}
    out = []
    for f in files:
        i = f['folder']
        if i >= len(folders):
            # 0xFFFD/0xFFFE/0xFFFF mean the data continues in another cabinet
            raise CabError('%r is in folder %d, outside this cabinet\'s %d '
                           'folder(s); multi-cabinet sets are not supported'
                           % (f['name'], i, len(folders)))
        if i not in streams:
            streams[i] = _inflate_folder(data, folders[i], cb_data_reserve)
        blob = streams[i][f['off']:f['off'] + f['size']]
        if len(blob) != f['size']:
            raise CabError('%r truncated: got %d of %d bytes'
                           % (f['name'], len(blob), f['size']))
        out.append((f['name'], blob))
    return out


def extract_single(data):
    """MSCF bytes -> the contents of the single file inside.

    WT payloads always wrap exactly one file. Rather than fail a whole
    conversion on the unseen multi-file case, take the first and say so.
    """
    members = extract(data)
    if not members:
        raise CabError('cabinet contains no files')
    if len(members) > 1:
        sys.stderr.write('mscab: cabinet holds %d files %s; using the first\n'
                         % (len(members), [n for n, _ in members]))
    return members[0][1]


def main():
    args = [a for a in sys.argv[1:] if a != '-o']
    out_dir = None
    if '-o' in sys.argv:
        out_dir = sys.argv[sys.argv.index('-o') + 1]
        args = [a for a in args if a != out_dir]
    if not args:
        sys.stderr.write((__doc__ or '').split('Usage:')[-1])
        return 2
    for p in args:
        with open(p, 'rb') as fh:
            members = extract(fh.read())
        for name, blob in members:
            print('%s: %s (%d bytes)' % (p, name, len(blob)))
            if out_dir:
                dest = os.path.join(out_dir, os.path.basename(name))
                os.makedirs(out_dir, exist_ok=True)
                with open(dest, 'wb') as fh:
                    fh.write(blob)
    return 0


if __name__ == '__main__':
    sys.exit(main())
