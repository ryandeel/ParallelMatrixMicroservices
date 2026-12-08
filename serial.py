import os

# force a single math thread BEFORE numpy loads (otherwise BLAS uses every core
# and this would not be a serial baseline)
for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(var, "1")

import time
import numpy as np


def main():
    N = int(os.getenv("N", "100"))

    t_start = time.perf_counter()                 # TOTAL time starts here

    # same matrices as coordinator.py
    rng = np.random.default_rng(42)
    A = rng.random((N, N))
    B = rng.random((N, N))
    t_setup = time.perf_counter()

    C = A @ B                                     # the whole multiply, one thread
    t_end = time.perf_counter()                   # TOTAL time ends here

    total = t_end - t_start
    print(f"N={N}, serial (1 process, 1 thread)", flush=True)
    print("---- timing (seconds) ----")
    print(f"setup (generate)               : {t_setup - t_start:.2f}")
    print(f"multiply                       : {t_end - t_setup:.2f}")
    print(f"TOTAL                          : {total:.2f}")
    print(f"RESULT workers=1 N={N} total={total:.3f} run={t_end - t_setup:.3f} algo=serial",
          flush=True)


if __name__ == "__main__":
    main()