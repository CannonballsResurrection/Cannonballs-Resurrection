#!/usr/bin/env python3
"""In-process WLD3 container decode wrapper around pywttools/wtextract.py.

decode_file(path) -> bytes   (decoded inner blob: geom / jpeg / etc.)
"""
import os
import sys

# pywttools is vendored in this repo; WSGO_PYWTTOOLS overrides for out-of-tree use.
_PYWT = os.environ.get('WSGO_PYWTTOOLS') or os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..', 'third-party', 'WTExtractor', 'pywttools')
if _PYWT not in sys.path:
    sys.path.insert(0, _PYWT)

import wtextract  # noqa: E402

import mscab  # noqa: E402

# wtextract.py only imports `os` inside its __main__ block; when we import it
# as a module the cab-extraction path references a missing `os`. Inject it.
wtextract.os = os


def _decode_payload(self, enc_key_table):
    """Replacement for wtextract.WTDecoder.decode_payload (wtextract.py:104)
    that unpacks the MSCF wrapper with mscab.py instead of patool.

    Every WT payload is a single-file MSZIP cabinet, i.e. plain DEFLATE that
    zlib handles directly. Upstream shells out to patool, which needs both
    file(1) and a cab extractor on PATH and otherwise emits the *still
    compressed* bytes with only a printed warning, so callers see 'MSCF'
    where a mesh should be (see mscab.py's docstring). Transcribed verbatim
    from upstream minus that branch.
    """
    decoded_data = bytearray((self.decodeByte(enc_key_table, inbyte)
                              for inbyte in self._read()))
    self.containscab = decoded_data[:4] == mscab.MSCF
    if self.containscab:
        decoded_data = bytearray(mscab.extract_single(decoded_data))
    self.outdata = decoded_data


wtextract.WTDecoder.decode_payload = _decode_payload


def decode_file(path):
    with open(path, 'rb') as f:
        dec = wtextract.WTDecoder(f)
        data = dec.decode()
    return bytes(data)


if __name__ == '__main__':
    for p in sys.argv[1:]:
        d = decode_file(p)
        sys.stderr.write('%s -> %d bytes, head=%s\n'
                         % (p, len(d), d[:8].hex()))
