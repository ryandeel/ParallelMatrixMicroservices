import os
import sys
import math
import time
import socket
import threading
import redis
import numpy as np

from common import send_block, recv_block


def redis_connection():
    host = os.getenv("REDIS_HOST", "redis")
    port = int(os.getenv("REDIS_PORT", "6379"))
    try:
        r = redis.Redis(host=host, port=port, decode_responses=True)
        r.ping()
        print("Connected to Redis", flush=True)
        return r
    except redis.ConnectionError as error:
        print(f"Failed to connect to Redis container: {error}")
        sys.exit(1)


def pad_to_multiple(M, q):
    n = M.shape[0]
    new_n = -(-n // q) * q
    if new_n == n:
        return M
    P = np.zeros((new_n, new_n), dtype=M.dtype)
    P[:n, :n] = M
    return P


def split_blocks(M, q):
    b = M.shape[0] // q
    return [[M[i*b:(i+1)*b, j*b:(j+1)*b].copy() for j in range(q)] for i in range(q)]


def main(r):
    p = int(os.environ["WORKERS"])
    q = math.isqrt(p)
    if q * q != p:
        print(f"WORKERS={p} is not a perfect square")
        sys.exit(1)
    N = int(os.getenv("N", "100"))

    t_start = time.perf_counter() # time starts

    rng = np.random.default_rng(42)
    A = rng.random((N, N))
    B = rng.random((N, N))
    A_blk = split_blocks(pad_to_multiple(A, q), q)
    B_blk = split_blocks(pad_to_multiple(B, q), q)
    t_setup = time.perf_counter()
    print(f"N={N}, {p} workers ({q}x{q} grid), block size {len(A_blk[0][0])}", flush=True)

    # wait for workers
    while r.hlen("workers") < p:
        time.sleep(0.2)
    addrs = r.hgetall("workers")
    t_ready = time.perf_counter()
    print("All workers registered", flush=True)

    # send then wait
    C_blk = [[None] * q for _ in range(q)]
    errors = []

    def talk(rank):
        try:
            i, j = divmod(rank, q)
            host, port = addrs[str(rank)].rsplit(":", 1)
            s = socket.create_connection((host, int(port)), timeout=30)
            s.settimeout(None)
            s.sendall(b"C")
            send_block(s, A_blk[i][(i + j) % q])
            send_block(s, B_blk[(i + j) % q][j])
            C_blk[i][j] = recv_block(s)
            s.close()
        except Exception as e:
            errors.append((rank, e))

    threads = [threading.Thread(target=talk, args=(rank,)) for rank in range(p)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    t_run = time.perf_counter()
    if errors:
        print("FAILED:", errors)
        sys.exit(1)

    # assemble
    C = np.block(C_blk)[:N, :N]
    t_end = time.perf_counter()

    total = t_end - t_start
    print("---- timing (seconds) ----")
    print(f"setup (generate + pad + split) : {t_setup - t_start:.2f}")
    print(f"wait for workers to register   : {t_ready - t_setup:.2f}")
    print(f"distribute + compute + collect : {t_run - t_ready:.2f}")
    print(f"assemble result                : {t_end - t_run:.2f}")
    print(f"TOTAL                          : {total:.2f}")
    print(f"RESULT workers={p} N={N} total={total:.3f} "
          f"run={t_run - t_ready:.3f}", flush=True)

    if N <= 3000 or os.getenv("VERIFY") == "1":
        print("Matches A @ B:", np.allclose(C, A @ B), flush=True)


if __name__ == "__main__":
    main(redis_connection())