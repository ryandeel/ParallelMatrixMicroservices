import os
import sys
import math
import time
import socket
import redis
import numpy as np

from common import send_block, recv_block, recv_all, exchange


def redis_connection():
    host = os.getenv("REDIS_HOST", "redis")
    port = int(os.getenv("REDIS_PORT", "6379"))
    try:
        r = redis.Redis(host=host, port=port, decode_responses=True)
        r.ping()
        return r
    except redis.ConnectionError as error:
        print(f"Failed to connect to Redis: {error}")
        sys.exit(1)


def connect(addr, tag, tries=60):
    """Connect to a peer and tell it who we are ('A', 'B' or 'C')."""
    host, port = addr.rsplit(":", 1)
    for _ in range(tries):
        try:
            s = socket.create_connection((host, int(port)), timeout=10)
            s.settimeout(None)
            s.sendall(tag)
            return s
        except OSError:
            time.sleep(0.5)
    raise ConnectionError(f"could not reach {addr}")


def main():
    r = redis_connection()

    p = int(os.environ["WORKERS"])
    q = math.isqrt(p)
    if q * q != p:
        print(f"WORKERS={p} is not a perfect square (need 4, 9, 16, ...)")
        sys.exit(1)

    # get rank
    rank = r.incr("rank") - 1
    i, j = divmod(rank, q)
    print(f"[worker {rank}] I am P({i},{j}) in a {q}x{q} grid", flush=True)

    # publish address
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 0))
    srv.listen()
    port = srv.getsockname()[1]
    ip = os.getenv("WORKER_HOST") or socket.gethostbyname(socket.gethostname())
    r.hset("workers", rank, f"{ip}:{port}")

    # wait for everybody
    while r.hlen("workers") < p:
        time.sleep(0.2)
    addrs = r.hgetall("workers")                  # {"0": "ip:port", ...}

    # a goes left b goes up
    left = i * q + (j - 1) % q
    up = ((i - 1) % q) * q + j
    out_A = connect(addrs[str(left)], b"A")
    out_B = connect(addrs[str(up)], b"B")

    # a arrives from right b arrives from below
    incoming = {}
    while len(incoming) < 3:
        conn, _ = srv.accept()
        tag = bytes(recv_all(conn, 1)).decode()
        incoming[tag] = conn
    in_A, in_B, coord = incoming["A"], incoming["B"], incoming["C"]

    # initial blocks
    A = recv_block(coord)
    B = recv_block(coord)
    b = A.shape[0]
    C = np.zeros((b, b))
    print(f"[worker {rank}] P({i},{j}) got {b}x{b} blocks, starting {q} rounds", flush=True)

    t_comp = t_comm = 0.0
    for rnd in range(q):
        t0 = time.perf_counter()
        C += A @ B
        t_comp += time.perf_counter() - t0

        if rnd < q - 1: # no shift after the last multiply
            t0 = time.perf_counter()
            A = exchange(out_A, A, in_A)
            B = exchange(out_B, B, in_B)
            t_comm += time.perf_counter() - t0

    send_block(coord, C)
    print(f"[worker {rank}] P({i},{j}) done: compute {t_comp:.2f}s, comm {t_comm:.2f}s", flush=True)

    for s in (out_A, out_B, in_A, in_B, coord, srv):
        s.close()


if __name__ == "__main__":
    main()