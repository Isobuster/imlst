---
name: clonezilla-to-imlst
description: Create an *.imlst file that lets IsoBuster open a CloneZilla image as one complete disk, to browse it and extract files without restoring it. Use when someone wants to open, explore, mount or recover files from a CloneZilla (PartClone, NTFSClone, PartImage) backup with IsoBuster, or has a folder with files such as sda-pt.sf, sda-gpt-1st and sda1.ntfs-ptcl-img.gz.aa.
---

# CloneZilla image to IsoBuster *.imlst

CloneZilla saves a disk as a folder: a file with the partition table plus one (often split) image per partition. An *.imlst lists those in order, with fillers in between, so that IsoBuster sees the original disk. This needs IsoBuster 5.5 or newer, or 5.9 if there are PartImage images (named like `sda1.aa` or `sda1.gz.aa`, without `-img`).

## Check the compression first

IsoBuster must be able to index the compressed data, which works for **gzip** and **bzip2** only. Look at the image names: `.gz` and `.bz2` are fine. `.zst`, `.xz`, `.lz4`, `.lzo`, `.lzip` and `.lzma` are not, so say so right away. The user then has to recompress, for instance on Linux or WSL, per partition, with enough free space and keeping the originals:

```
cat sda1.ext4-ptcl-img.zst* | zstd -dc | gzip -c > /new/folder/sda1.ext4-ptcl-img.gz
```

Also copy `*-pt.sf`, `*-gpt-1st`, `*-mbr` and `*-hidden-data-after-mbr` to the new folder, and use that one. For new backups: choose gzip in CloneZilla's expert mode.

## Create it

**With access to the image folder**, run the script (Python 3, nothing to install):

```
python scripts/clonezilla_to_imlst.py "<image folder>" --print
```

Without `--print` it writes `<disk>.imlst` into the image folder. It reads a few KB per image, and doesn't change or overwrite anything.

**Without access** (usual in a chat, the images are huge), ask for:
1. the output of `dir` in the image folder (names and exact sizes)
2. the content of the `*-pt.sf` file

Then recreate that folder here with stub files, and run the same script on it. Make the stubs sparse, with the listed size (`truncate -s 17408 sda-gpt-1st`), and give `*-pt.sf` its real content. For stubs the script trusts the file names. The user can also run the script on their own computer.

## If no code can be run

1. Take the partitions from `*-pt.sf`, sorted by `start`. `start` and `size` are in sectors (`sector-size`, else 512); convert to bytes.
2. First line: `sda-gpt-1st`. On an MBR disk: `sda-mbr`, then `sda-hidden-data-after-mbr` if it exists.
3. Before each partition, fill any gap: `\\*\Filler:<start minus end of what precedes>`. With the usual start at sector 2048 and a 17408 byte GPT file that is 1031168.
4. Per partition, `\\#\img()` and its image. Join split parts with `||||`. If the name doesn't show the compression (`sda1.aa`, `sda3.ntfs-img.aa`), add `\\#\gz()`.
5. A partition without (usable) image, such as swap, still takes up space: `\\*\sda2:-<size>`. The minus makes it unreadable instead of pretending it's empty.

If there's an image of the whole disk (`sda.dd-ptcl-img..`, no partition number), only that is needed, without `\\#\img()`: `\\#\gz()sda.dd-ptcl-img.aa||sda.dd-ptcl-img.ab`

Example:

```
// Needs IsoBuster >= 5.5

sdc-gpt-1st
\\*\Filler:1031168
\\#\img()sdc1.vfat-ptcl-img.gz
\\#\img()\\#\gz()sdc2.aa||||sdc2.ab||||sdc2.ac
\\#\img()sdc3.ntfs-ptcl-img.gz.aa||||sdc3.ntfs-ptcl-img.gz.ab
```

Save with CRLF line endings.

## Hand over

Pass on each WARNING of the script in plain words. Tell the user to keep the *.imlst in the image folder (the names in it are relative) and open it in IsoBuster. If it doesn't work, test one partition on its own with an *.imlst that has only that `\\#\img()` line: if that works, the positions are wrong; if not, the image or its compression is the problem.

Known limits:
- **MBR disks with logical partitions:** CloneZilla doesn't store the whole chain of partition tables, so IsoBuster may not list them. Use an *.ibpt (https://github.com/Isobuster/ibpt), or an *.imlst per partition.
- **LVM:** each volume has its own image, outside the partition table. Make an *.imlst per volume.
- **Encrypted images** (eCryptfs) can't be opened.

Full *.imlst syntax: https://github.com/Isobuster/imlst
