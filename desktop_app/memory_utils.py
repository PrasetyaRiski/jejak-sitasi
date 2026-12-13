"""Cross-platform memory optimization & trimming utilities for Linux and Windows."""

from __future__ import annotations

import ctypes
import gc
import sys


def trim_memory() -> None:
    """Run garbage collection and return unallocated heap memory to the OS kernel."""
    try:
        gc.collect()
    except Exception:
        pass

    # Linux: tell glibc allocator to release free heap memory pages back to kernel
    if sys.platform.startswith("linux"):
        try:
            libc = ctypes.CDLL("libc.so.6")
            if hasattr(libc, "malloc_trim"):
                libc.malloc_trim(0)
        except Exception:
            pass

    # Windows: trim the process working set back to the Windows memory manager
    elif sys.platform == "win32":
        try:
            # -1, -1 tells Windows to trim working set memory
            ctypes.windll.kernel32.SetProcessWorkingSetSize(-1, -1)
        except Exception:
            pass
