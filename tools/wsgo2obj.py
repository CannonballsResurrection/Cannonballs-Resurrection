#!/usr/bin/env python3
"""wsgo2obj - convert WildTangent .wsgo mesh files to OBJ + MTL + textures.

Standalone converter for the WildTangent Web Driver mesh format used by
Cannonballs! (2002) and other WT titles of that era. Decodes the WLD3
container, then the byte-exact "geom"/VIPM geometry (format fully solved by
disassembling WDENGINE.dll; spec: format-research/GEOM_MESH_FORMAT_SOLVED.md,
minimal reference decoder: tools/wsgo_decode_SOLVED.py).

Decoded geom layout (parse_geom in tools/wsgo_export_skinned.py):

  "moeg" header: version, chunk count A, material-name count B, material
  count C; A x 64B inverse-bind matrices; B material names; A chunk (bone)
  headers; C material palettes; then one ViPm blob per material.

  ViPm blob: u32 vertex count N at +8, index count at +12, 124B header, then
  9 packed per-vertex components (x,y,z, r,g,b, a, u,v) + 3 normal
  components. Each component = [f32 min][f32 max] + N high bytes + N low
  bytes in 8192-element batches (byte-PLANAR 16-bit quantization,
  value = min + ((hi<<8)|lo)/65535 * (max-min)); constant components store 4
  filler bytes instead. Faces = u16 triangle indices.

Output per input mesh: an OBJ (positions, UVs, normals, vertex colors when
present, one group per material), an MTL referencing decoded textures, and a
model.json manifest for directory inputs. Skeleton + skin weights don't fit
in OBJ; use tools/wsgo_export_skinned.py for a skinned JSON export.

Usage:
  python3 tools/wsgo2obj.py actor.wsgo                # single file -> ./wsgo-out/
  python3 tools/wsgo2obj.py MEDIA/OBJECTS/SHIP        # whole model dir
  python3 tools/wsgo2obj.py *.wsgo -o converted/      # many files, chosen out dir

Sibling .wsbm files in the same directory as each .wsgo are decoded to
JPEG/PNG into <out>/textures/ and referenced from the MTL. Only dependency
beyond the standard library is numpy. Nothing here is specific to this repo's
asset layout; point it at .wsgo files from any WildTangent game and file an
issue if one fails to decode.
"""
import argparse
import glob
import json
import os
import struct
import sys
import traceback

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import container  # noqa: E402
from wsgo_export_skinned import parse_geom  # noqa: E402

GEOM_MAGIC = bytes.fromhex('17fc8e07')


# ---------------------------------------------------------------------------
# decode
# ---------------------------------------------------------------------------
def decode_meshes(gb):
    """Byte-exact decode of a container-decoded geom blob -> list of per-
    material mesh dicts (pos/uv/normals/colors/faces)."""
    geom = parse_geom(gb)
    meshes = []
    for m in geom['meshes']:
        tris = m['tris'].reshape(-1, 3)
        tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) &
                    (tris[:, 0] != tris[:, 2])]          # drop degenerate padding tris
        rgb = m['rgb']
        colors = None
        if not np.allclose(rgb, rgb[0]):                 # real per-vertex color
            colors = rgb / 255.0
        meshes.append({'V': m['pos'], 'UV': m['uv'], 'N': m['normals'],
                       'C': colors, 'faces': tris, 'vcount': m['N'],
                       'skinned': m['skin'] is not None})
    return geom, meshes


# ---------------------------------------------------------------------------
# emit
# ---------------------------------------------------------------------------
def write_obj(path, meshes, mtl_name, name):
    """All material meshes of one .wsgo into one OBJ, one group per material.
    v/vt/vn share indices (components are per-vertex in the format)."""
    lines = ['mtllib %s' % mtl_name, 'o %s' % name]
    for m in meshes:
        C = m['C']
        for i, v in enumerate(m['V']):
            if C is not None:
                lines.append('v %.6f %.6f %.6f %.4f %.4f %.4f'
                             % (v[0], v[1], v[2], C[i][0], C[i][1], C[i][2]))
            else:
                lines.append('v %.6f %.6f %.6f' % (v[0], v[1], v[2]))
        for uv in m['UV']:
            # flip V for OBJ/OpenGL convention (origin bottom-left)
            lines.append('vt %.6f %.6f' % (uv[0], 1.0 - uv[1]))
        if m['N'] is not None:
            for nv in m['N']:
                lines.append('vn %.6f %.6f %.6f' % (nv[0], nv[1], nv[2]))
    off = 0
    for mi, m in enumerate(meshes):
        lines.append('g mat%d' % mi)
        lines.append('usemtl mat%d' % mi)
        has_n = m['N'] is not None
        for f in m['faces']:
            a, b, c = f[0] + 1 + off, f[1] + 1 + off, f[2] + 1 + off
            if has_n:
                lines.append('f %d/%d/%d %d/%d/%d %d/%d/%d'
                             % (a, a, a, b, b, b, c, c, c))
            else:
                lines.append('f %d/%d %d/%d %d/%d' % (a, a, b, b, c, c))
        off += m['vcount']
    with open(path, 'w') as fh:
        fh.write('\n'.join(lines) + '\n')


def write_mtl(path, textures):
    lines = []
    for mi, tex in enumerate(textures):
        lines += ['newmtl mat%d' % mi, 'Ka 0.4 0.4 0.4', 'Kd 0.9 0.9 0.9',
                  'Ks 0 0 0', 'd 1.0', 'illum 1']
        if tex:
            lines.append('map_Kd %s' % tex)
    with open(path, 'w') as fh:
        fh.write('\n'.join(lines) + '\n')


def decode_textures(rdir, tex_dir):
    """Decode every sibling .wsbm in rdir into tex_dir; return image filenames."""
    wsbms = sorted(glob.glob(os.path.join(rdir, '*.wsbm')))
    if not wsbms:
        return []
    os.makedirs(tex_dir, exist_ok=True)
    out = []
    for w in wsbms:
        try:
            data = container.decode_file(w)
            stem = os.path.splitext(os.path.basename(w))[0]
            if data[:2] == b'\xff\xd8':
                fn = stem + '.jpg'
            elif data[:8] == b'\x89PNG\r\n\x1a\n':
                fn = stem + '.png'
            else:
                fn = stem + '.bin'
            with open(os.path.join(tex_dir, fn), 'wb') as fh:
                fh.write(data)
            if fn.endswith(('.jpg', '.png')):
                out.append(fn)
        except Exception as e:
            print('  tex FAIL %s: %s' % (os.path.basename(w), e))
    return out


def _identity():
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


_REFLECT = ('reflection', 'breflection', 'refraction', 'white', 'reflect')
_GENERIC = ('default', 'material')


def _diffuse_candidates(tex_files):
    cands = [t for t in tex_files
             if not any(k in os.path.splitext(t)[0].lower() for k in _REFLECT)]
    return cands or list(tex_files)


def texture_for_material(matname, model_name, tex_files, rdir):
    """Match a geom material name ('rail', 'light', '1 - Default', ...) to a
    decoded texture. Real names match their .wsbm stem directly or via the
    '<name>o' object-texture convention; generic 3ds-max names ('1 - Default',
    'Material #11') fall back to a model-name match, then the main 'o' skin,
    then the largest texture."""
    if not tex_files:
        return None
    cands = _diffuse_candidates(tex_files)
    mn = matname.lower().strip()
    if not any(g in mn for g in _GENERIC):
        for t in cands:
            stem = os.path.splitext(t)[0].lower()
            if stem == mn or stem == mn + 'o' or stem.rstrip('o') == mn:
                return t
    pl = model_name.lower()
    for t in cands:
        stem = os.path.splitext(t)[0].lower()
        if stem == pl or stem == pl + 'o' or pl in stem or stem.rstrip('o') == pl:
            return t
    for t in cands:
        if os.path.splitext(t)[0].lower().endswith('o'):
            return t
    cands.sort(key=lambda t: os.path.getsize(os.path.join(
        rdir, os.path.splitext(t)[0] + '.wsbm')) if os.path.exists(
        os.path.join(rdir, os.path.splitext(t)[0] + '.wsbm')) else 0,
        reverse=True)
    return cands[0]


def bbox(meshes):
    V = np.vstack([m['V'] for m in meshes])
    return V.min(0).tolist(), V.max(0).tolist()


def convert_file(gp, out_dir, tex_files, rdir, model_name):
    """Convert one .wsgo into out_dir. Returns a (part, status, detail) tuple
    plus a manifest part dict (or None for non-geom/failed meshes)."""
    part = os.path.splitext(os.path.basename(gp))[0]
    try:
        gb = container.decode_file(gp)
        if gb[:4] != GEOM_MAGIC:
            return (part, 'not_geom', gb[:4].hex()), None
        geom, meshes = decode_meshes(gb)
    except Exception as e:
        return (part, 'FAIL', str(e)), None
    obj_name = '%s.obj' % part
    mtl_name = '%s.mtl' % part
    texs = [texture_for_material(mn, model_name, tex_files, rdir)
            for mn in (geom['matnames'] or [''] * len(meshes))[:len(meshes)]]
    texs += [None] * (len(meshes) - len(texs))
    write_obj(os.path.join(out_dir, obj_name), meshes, mtl_name, part)
    write_mtl(os.path.join(out_dir, mtl_name),
              [('textures/%s' % t) if t else None for t in texs])
    nv = sum(m['vcount'] for m in meshes)
    nf = sum(len(m['faces']) for m in meshes)
    detail = '%dv/%dtris %dmat%s%s' % (
        nv, nf, len(meshes),
        ' vcolor' if any(m['C'] is not None for m in meshes) else '',
        ' skinned' if any(m['skinned'] for m in meshes) else '')
    bmin, bmax = bbox(meshes)
    entry = {
        'mesh': obj_name,
        'textures': [t for t in texs if t],
        'transform': _identity(),
        '_vcount': nv, '_faces': nf, '_materials': geom['matnames'],
        '_bones': [c['name'] for c in geom['chunks']],
        '_bbmin': bmin, '_bbmax': bmax,
    }
    return (part, 'ok', detail), entry


def is_primary(part):
    """Debris and decorative brush meshes are separate destroy/scatter
    effects, not part of the standing prop; they're converted to disk but
    excluded from the assembled model.json manifest."""
    pl = part.lower()
    return not (pl.startswith('debris') or pl.startswith('brush'))


def find_wsgos(path):
    """Resolve an input path to (model_name, resource_dir, [wsgo files]).

    A directory input may be the resource dir itself or a model dir with a
    resources/ child (the WT on-disk layout, e.g. MEDIA/OBJECTS/SHIP)."""
    if os.path.isfile(path):
        return (os.path.splitext(os.path.basename(path))[0],
                os.path.dirname(os.path.abspath(path)) or '.', [path])
    rdir = path
    files = sorted(glob.glob(os.path.join(rdir, '*.wsgo')))
    if not files and os.path.isdir(os.path.join(path, 'resources')):
        rdir = os.path.join(path, 'resources')
        files = sorted(glob.glob(os.path.join(rdir, '*.wsgo')))
    return os.path.basename(os.path.abspath(path).rstrip('/')), rdir, files


def process_input(path, out_root):
    name, rdir, files = find_wsgos(path)
    if not files:
        print('== %s: no .wsgo files found' % path)
        return {'name': name, 'status': [('-', 'no_wsgo', path)]}
    single_file = os.path.isfile(path)
    out_dir = out_root if single_file else os.path.join(out_root, name)
    os.makedirs(out_dir, exist_ok=True)
    tex_files = decode_textures(rdir, os.path.join(out_dir, 'textures'))

    print('== %s' % name)
    status = []
    parts = []
    for gp in files:
        st, entry = convert_file(gp, out_dir, tex_files, rdir, name)
        part = st[0]
        if entry is not None and not is_primary(part):
            st = (part, 'debris', '%dv (excluded from model.json)'
                  % entry['_vcount'])
            entry = None
        if entry is not None:
            parts.append(entry)
        status.append(st)
        print('   %-14s %-8s %s' % st)

    # a manifest only makes sense for a multi-part model directory
    if not single_file:
        manifest = {
            'name': name,
            'upAxis': 'Y',
            'scale': 1.0,
            'parts': [{'mesh': p['mesh'], 'textures': p['textures'],
                       'transform': p['transform']} for p in parts],
            '_debug': parts,
            '_status': status,
        }
        with open(os.path.join(out_dir, 'model.json'), 'w') as fh:
            json.dump(manifest, fh, indent=2, default=str)
    return {'name': name, 'out': out_dir, 'status': status,
            'parts': len(parts)}


def main():
    ap = argparse.ArgumentParser(
        description='Convert WildTangent .wsgo meshes to OBJ+MTL+textures.',
        epilog='Inputs may be .wsgo files or model directories (a dir '
               'containing .wsgo files, or one with a resources/ child). '
               'Sibling .wsbm textures are decoded automatically.')
    ap.add_argument('inputs', nargs='+', metavar='WSGO_OR_DIR',
                    help='.wsgo file(s) or model director(ies)')
    ap.add_argument('-o', '--out', default='wsgo-out',
                    help='output directory (default: ./wsgo-out)')
    args = ap.parse_args()

    summary = []
    for path in args.inputs:
        try:
            summary.append(process_input(path, args.out))
        except Exception as e:
            traceback.print_exc()
            summary.append({'name': path, 'error': str(e)})
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, '_summary.json'), 'w') as fh:
        json.dump(summary, fh, indent=2, default=str)
    ok = sum(1 for r in summary
             for s in r.get('status', []) if s[1] in ('ok', 'debris'))
    fail = sum(1 for r in summary
               for s in r.get('status', []) if s[1] == 'FAIL')
    print('\n%d mesh(es) converted, %d failed -> %s' % (ok, fail, args.out))
    return 1 if fail and not ok else 0


if __name__ == '__main__':
    sys.exit(main())
