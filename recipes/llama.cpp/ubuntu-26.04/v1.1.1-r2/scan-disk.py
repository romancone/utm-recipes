#!/usr/bin/env python3
"""scan-disk.py <raw disk image> <string>...: exit 1 and name the strings found anywhere on the image, else exit 0.

Used by build.sh after export: the build key must be nowhere on the disk, not even in freed blocks.
A byte search over the whole image; grep is unusably slow on an image that is mostly zeros."""
import mmap, sys
f = open(sys.argv[1], "rb")
m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
hits = [s for s in sys.argv[2:] if m.find(s.encode()) != -1]
print("found: " + " ".join(hits) if hits else "not found")
sys.exit(1 if hits else 0)
