"""Create IsoBuster *.imlst file(s) for a CloneZilla image folder.

    python clonezilla_to_imlst.py "<CloneZilla image folder>"           writes <disk>.imlst into that folder
    python clonezilla_to_imlst.py "<CloneZilla image folder>" --print   shows the result, writes nothing

Only reads the image files (a few KB of each) and never overwrites an existing file.
"""
import bz2, os, re, sys, zlib

MAGIC = [(b'\x1f\x8b', 'gz'), (b'BZh', 'bz2'), (b'\x28\xb5\x2f\xfd', 'zstd'), (b'\xfd7zXZ', 'xz'), (b'\x04\x22\x4d\x18', 'lz4'),
         (b'\x89LZO', 'lzo'), (b'LZIP', 'lzip'), (b'LRZI', 'lrzip'), (b'\x5d\x00\x00', 'lzma')]
EXT = {'gz': 'gz', 'bz2': 'bz2', 'zst': 'zstd', 'xz': 'xz', 'lz4': 'lz4', 'lzo': 'lzo', 'lzip': 'lzip', 'lz': 'lzip',
       'lrz': 'lrzip', 'lzma': 'lzma', 'uncomp': None}
INDEXABLE = ('gz', 'bz2')       # the only compressions in which IsoBuster can seek
SPLIT = re.compile(r'\.([a-z]{2,3}|\d{3})$')


def is_split(name):
    m = SPLIT.search(name)
    return bool(m) and m.group(1) not in EXT and m.group(1) not in ('img', 'dd', 'md5')


def split_index(suffix):
    if suffix.isdigit():
        return int(suffix)
    n = 0
    for c in suffix:
        n = n * 26 + ord(c) - 97
    return n


def find_image(files, dev, warn):
    """All files that together make up the image of one device (sda1, sda, ..), in order."""
    groups = {}
    for f in files:
        if not f.startswith(dev + '.'):
            continue
        stem = SPLIT.sub('', f) if is_split(f) else f
        last = stem.rsplit('.', 1)[-1]
        if is_split(f) or last in EXT or last.endswith('-img') or last == 'img':
            groups.setdefault(stem, []).append(f)
    if not groups:
        return []
    if len(groups) > 1:
        warn('%s: more than one image found (%s); used the first' % (dev, ', '.join(sorted(groups))))
    parts = sorted(groups[sorted(groups)[0]])
    if is_split(parts[0]):
        have = [split_index(SPLIT.search(p).group(1)) for p in parts]
        if have != list(range(len(have))):
            warn('%s: split parts are missing (found %s)' % (dev, ', '.join(parts)))
    return parts


def inspect(folder, parts, warn):
    """-> (compression, image format, device size or None)"""
    with open(os.path.join(folder, parts[0]), 'rb') as fh:
        raw = fh.read(1 << 20)
    if not raw.strip(b'\0') and not parts[0].endswith('.uncomp'):       # stub file: go by the name only
        named = [EXT[e] for e in parts[0].split('.')[1:] if EXT.get(e)]
        if not named:
            warn('%s: content not available and no telling extension; assumed gzip' % parts[0])
        return (named or ['gz'])[0], None if 'img' in parts[0] else 'PartImage', None       # only PartImage has no -img in its name
    comp = next((n for m, n in MAGIC if raw.startswith(m)), None)
    head = raw
    try:
        if comp == 'gz':
            head = zlib.decompressobj(31).decompress(raw, 4096)
        elif comp == 'bz2':
            head = bz2.BZ2Decompressor().decompress(raw, 4096)
    except (OSError, EOFError, zlib.error):
        head = b''
        warn('%s: cannot be decompressed, damaged?' % parts[0])
    if comp and comp not in INDEXABLE:
        return comp, None, None
    if head.startswith(b'partclone-image'):
        return comp, 'PartClone', int.from_bytes(head[52:60], 'little') if head[30:34] == b'0002' else None
    if head.startswith(b'\0ntfsclone-image'):
        return comp, 'NTFSClone', int.from_bytes(head[22:30], 'little')
    if head.startswith(b'PaRtImAgE-VoLuMe'):
        return comp, 'PartImage', None
    return comp, 'raw', None


def filename(parts, comp, wrap_img):
    """Multi-filename for one image. Parts of a nested (decompressed, interpreted) file need doubled separators."""
    sep = '|' * ((2 if wrap_img else 1) * (2 if comp else 1))
    prefix = r'\\#\img()' if wrap_img else ''
    if comp and not re.search(r'\.%s(\.[a-z]+|\.\d+)?$' % comp, parts[0]):
        prefix += '\\\\#\\%s()' % comp
    return prefix + sep.join(parts)


def filler(name, size, unreadable=False):
    return '\\\\*\\%s:%s%d' % (name, '-' if unreadable else '', size)


def convert(folder, files, sf):
    dev = sf[:-len('-pt.sf')]
    out, warnings = ['// Needs IsoBuster >= 5.5'], []
    warn = warnings.append

    whole = find_image(files, dev, warn)
    if whole:
        comp, _, _ = inspect(folder, whole, warn)
        if comp and comp not in INDEXABLE:
            return None, warnings + ['%s is %s compressed, IsoBuster needs gzip or bzip2' % (whole[0], comp)]
        return out + ['', '// Full disk image', filename(whole, comp, False)], warnings

    text = open(os.path.join(folder, sf), encoding='utf-8', errors='replace').read()
    m = re.search(r'^sector-size:\s*(\d+)', text, re.M)
    sector = int(m.group(1)) if m else 512
    table = []
    for m in re.finditer(r'^/dev/(\S+)\s*:\s*start=\s*(\d+),\s*size=\s*(\d+)(?:,\s*(?:type|Id)=\s*([^,\s]+))?', text, re.M):
        name, start, size, kind = m.group(1), int(m.group(2)) * sector, int(m.group(3)) * sector, (m.group(4) or '').lower()
        if size and kind not in ('5', 'f', '85', '05', '0f'):           # skip extended containers
            table.append((start, size, name))
        elif size:
            warn('This disk has an extended partition. Only the main partition table is stored by CloneZilla, '
                 'so logical partitions may not be listed (see *.ibpt in SKILL.md)')
    table.sort()
    if not table:
        return None, warnings + ['no partitions found in %s' % sf]

    pos = 0
    out.append('')
    for f in ([dev + '-gpt-1st'] if dev + '-gpt-1st' in files else [dev + '-mbr', dev + '-hidden-data-after-mbr']):
        if f in files:
            size = os.path.getsize(os.path.join(folder, f))
            if pos + size > table[0][0]:                                # never run into the first partition
                cut = pos + size - table[0][0]
                f, size = '\\\\#\\(,%d)%s' % (cut, f), size - cut
            if size > 0:
                out.append(f)
                pos += size
    if not pos:
        return None, warnings + ['no %s-gpt-1st or %s-mbr file, so there is no partition table to start from' % (dev, dev)]

    usable = 0
    for start, size, name in table:
        if start < pos:
            warn('%s overlaps the previous partition; left out' % name)
            continue
        if start > pos:
            out += ['', filler('Filler', start - pos)]
        pos = start + size
        parts = find_image(files, name, warn)
        comp, fmt, dsize = inspect(folder, parts, warn) if parts else (None, None, None)
        if not parts or (comp and comp not in INDEXABLE):
            why = '%s compressed, IsoBuster needs gzip or bzip2' % comp if parts else 'no image in this folder'
            warn('%s: %s; its space is marked unreadable' % (name, why))
            out += ['', '// %s: %s' % (name, why), filler(name, size, True)]
            continue
        usable += 1
        out += ['', '// %s%s' % (name, ': ' + fmt if fmt else ''), filename(parts, comp, True)]
        if fmt == 'PartImage':
            out[0] = '// Needs IsoBuster >= 5.9'
            warn('%s is a PartImage image, which needs IsoBuster 5.9 or newer' % name)
        if dsize and dsize > size:
            warn('%s: image is %d bytes larger than its partition, what follows will be misaligned' % (name, dsize - size))
        elif dsize and dsize < size:
            out.append(filler('Filler after ' + name, size - dsize))
    if not usable:
        return None, warnings
    return out, warnings


def main():
    args = [a for a in sys.argv[1:] if a != '--print']
    if len(args) != 1 or not os.path.isdir(args[0]):
        sys.exit(__doc__)
    folder = args[0]
    files = sorted(f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f)))
    tables = [f for f in files if f.endswith('-pt.sf')]
    failed = not tables
    if failed:
        print('No *-pt.sf file: this is not a CloneZilla image folder, or it holds LVM / single volumes only.')
    for sf in tables:
        lines, warnings = convert(folder, files, sf)
        name = sf[:-len('-pt.sf')] + '.imlst'
        for w in warnings:
            print('WARNING: ' + w)
        if lines is None:
            print('NOT CREATED: ' + name)
            failed = True
        elif '--print' in sys.argv:
            print('--- %s\n%s' % (name, '\n'.join(lines)))
        else:
            data = '\r\n'.join(lines) + '\r\n'
            enc = 'ascii' if data.isascii() else 'utf-8-sig'
            try:
                with open(os.path.join(folder, name), 'xb') as fh:
                    fh.write(data.encode(enc))
                print('Created ' + os.path.join(folder, name))
            except FileExistsError:
                print('NOT CREATED: %s already exists' % name)
                failed = True
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
