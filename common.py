import socket
import struct
import threading
import numpy as np

HEADER = struct.Struct("!II")
DTYPE = np.float64
ITEM = 8


def recv_all(sock, n):
    buf = bytearray(n)
    view = memoryview(buf)
    got = 0
    while got < n:
        r = sock.recv_into(view[got:], n - got)
        if r == 0:
            raise ConnectionError("socket closed before all data arrived")
        got += r
    return buf


def send_block(sock, arr):
    arr = np.ascontiguousarray(arr, dtype=DTYPE)
    sock.sendall(HEADER.pack(*arr.shape))
    sock.sendall(arr.data)


def recv_block(sock):
    rows, cols = HEADER.unpack(recv_all(sock, HEADER.size))
    raw = recv_all(sock, rows * cols * ITEM)
    return np.frombuffer(raw, dtype=DTYPE).reshape(rows, cols).copy()


def exchange(send_sock, send_arr, recv_sock):
    t = threading.Thread(target=send_block, args=(send_sock, send_arr))
    t.start()
    received = recv_block(recv_sock)
    t.join()
    return received


# test
if __name__ == "__main__":
    # round trip
    a, b = socket.socketpair()
    M = np.random.rand(7, 5)
    threading.Thread(target=send_block, args=(a, M)).start()
    assert np.array_equal(recv_block(b), M)
    print("round trip: PASS")

    # ring of 4 'workers' all shifting big blocks at once
    n = 4
    pairs = [socket.socketpair() for _ in range(n)]
    blocks = [np.full((2000, 2000), float(i)) for i in range(n)]
    out = [None] * n

    def worker(i):
        out[i] = exchange(pairs[i][0], blocks[i], pairs[(i - 1) % n][1])

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert all(out[i][0, 0] == float((i - 1) % n) for i in range(n))
    print("ring exchange of 32 MB blocks: PASS (no deadlock)")