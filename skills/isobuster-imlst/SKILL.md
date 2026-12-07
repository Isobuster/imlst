---
name: isobuster-imlst
description: Write, explain or fix IsoBuster *.imlst files and "filename magic" (multi-filenames and prefixes such as \\#\img(), \\#\gz(), \\#\zip(), \\*\filler). Use whenever someone wants IsoBuster to open several files or drives as one, join split or spanned images, skip a header or footer, insert missing sectors, open an image inside a zip, gz or bz2, or rebuild a disk from separate partition images, even if they do not mention imlst. For a CloneZilla folder use clonezilla-to-imlst if available.
---

# IsoBuster *.imlst files

An *.imlst is a plain text file. IsoBuster joins everything listed in it, top to bottom, into one virtual file and opens that as an image or drive. Nothing is copied or changed on disk. The syntax is specific to IsoBuster: use only what is described here, and don't guess prefixes or options.

Specification: https://github.com/Isobuster/imlst

## Basics

- One file or drive per line. Blank lines are fine.
- `//` starts a comment, on its own line or after a filename.
- Paths are absolute, or relative to the folder of the *.imlst. Write Windows paths as they are: no quotes, no escaped backslashes.
- `\\path=c:\clones\` on its own line sets the folder for names without a full path (5.5).
- **The extension of the first file tells IsoBuster what type of image it is.** If it's missing or wrong, start with an empty virtual file that has the right one: `\\*\.iso:0`
- An *.imlst can list other *.imlst files, and an [*.ibpt](https://github.com/Isobuster/ibpt) partition table to use instead of the one on disk (5.5).
- Drives: `\\.\PhysicalDrive2` or `\\.\D:`
- A line in an *.imlst equals one `|`-separated piece of a multi-filename on the command line: `a.dsk|b.dsk`

## Building blocks

| Syntax | Does | Since |
|---|---|---|
| `\\*\Name:Size` or `\\*\Name:Size:Pattern` | Virtual file of Size bytes, filled with 0x00 or the Pattern byte | 5.3 |
| `\\*\Name:-Size` | Same, but reading it gives read errors: for data that is lost | 5.3 |
| `\\#\(Header,Footer)file` | Ignores the first Header bytes and the last Footer bytes | 5.4 |
| `\\#\zip(*.cue)file.zip` | Opens the matching file inside a zip, plus the files it refers to | 5.5 |
| `\\#\gz()file` / `\\#\bz2()file` | Says that a file is gzip / bzip2 when its extension doesn't. `\\#\zl()` (zlib) is interchangeable with `\\#\gz()` | 5.5 |
| `\\#\img(Offset,BlockSize,Size,Options)file` | Interprets an image file (vdi, PartClone, ..) and uses its content as a plain file | 5.5 |
| `\\#\ofd(Title,Filter,Options)path` | Asks the user to pick a file; option `m` allows several. Escape `)` in the title as `\)` | 5.5 |

Details that matter:

- **Virtual file:** Name needs at least one character (`.dsk` will do). Size is decimal or hex (`0x200`, `200h`).
- **Range:** Footer is how much to *ignore at the end*. It is not a length or an end address. To take Length bytes from Offset: `Footer = FileSize - Offset - Length`, so ask for the exact file size. Either may be omitted: `\\#\(512)f`, `\\#\(,512)f`.
- **img():** leave everything empty unless there's a reason. Size `-1` means: derive the size from the MBR/GPT in this file. Option `r` reads raw, for instance 2352 instead of 2048 bytes per block for CD.
- Prefixes stack and apply from right to left: `\\#\img()\\#\gz()sdc3.ntfs-img` first decompresses, then interprets.

Compressed files must be gzip, zlib, bzip2 or zip. IsoBuster needs to index these to read at any position. xz, zstd, lz4, lzo, lzip and lzma don't work and must be recompressed first.

## Split files inside a compressed or interpreted file

Plain split files can simply be listed on separate lines. But once a piece is decompressed or interpreted, its parts must stay together, otherwise part 1 becomes a file of its own and the rest is added as unrelated data. Double the separator for each level:

| The parts form | Separator |
|---|---|
| a plain file | new line, or `\|` |
| one compressed file, or one `\\#\img()` file | `\|\|` |
| a compressed file inside `\\#\img()` | `\|\|\|\|` |

```
disk.dsk.gz.001||disk.dsk.gz.002||disk.dsk.gz.003
\\#\img()sdc1.ntfs-ptcl-img.gz.aa||||sdc1.ntfs-ptcl-img.gz.ab
```

`<` and `>` do the doubling for you, one pair per level. This is the same as the last line:

```
\\#\img()<<sdc1.ntfs-ptcl-img.gz.aa|sdc1.ntfs-ptcl-img.gz.ab>>
```

## Examples

Two drives as one:
```
\\.\PhysicalDrive2
\\.\PhysicalDrive3
```

An ISO that misses its first 100 blocks of 2048 bytes:
```
\\*\.iso:204800
c:\file.iso
```

Three dumps, each with a 512 byte header to skip:
```
\\#\(512)1.dsk
\\#\(512)2.dsk
\\#\(512)3.dsk
```

A whole disk from a saved partition table and partition images. Each partition must land exactly where the table says, so fill the gaps (here the first partition starts at 1048576 and gpt.img is 17408 bytes):
```
gpt.img
\\*\Filler:1031168
\\#\img()sdc1.vdi
\\#\img()sdc2.partclone.gz
```

## Working method

1. Find out what the pieces are, their order, and exact sizes in bytes (on Windows: `dir`). Ask for what is missing; don't invent names or sizes.
2. If positions matter, calculate every offset in bytes and check that the total adds up. Use code for this.
3. Write the file with CRLF line endings, as ASCII, or as UTF-8 with BOM if a name needs it. Put `// Needs IsoBuster >= x.x` on top, for the newest feature used.
4. Give the user the file, say where to save it (relative names!) and to open it with IsoBuster. If the result looks wrong, check the order, the first extension and the offsets first.

To repair data, describe what is there and missing; never suggest writing to the original drive or files.
