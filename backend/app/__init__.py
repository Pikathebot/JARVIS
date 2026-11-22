"""Jarvis Assistant Backend Application Package."""
import os

# Before anything imports numpy: OpenBLAS commits ~26 MB per thread (28 on the 14700HX = ~740 MB
# never touched, counted against the commit limit). Nothing here does heavy BLAS work.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
