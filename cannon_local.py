import numpy as np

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


def assemble(blocks, q):
    return np.block(blocks)


def cannon(A, B, q, verbose=False):
    n = A.shape[0]
    A_p, B_p = pad_to_multiple(A, q), pad_to_multiple(B, q)
    b = A_p.shape[0] // q

    A_blk = split_blocks(A_p, q)
    B_blk = split_blocks(B_p, q)

    # initial skew
    A_cur = [[A_blk[i][(j + i) % q] for j in range(q)] for i in range(q)]
    B_cur = [[B_blk[(i + j) % q][j] for j in range(q)] for i in range(q)]

    C_blk = [[np.zeros((b, b)) for _ in range(q)] for _ in range(q)]

    for r in range(q):
        # every worker multiplies what it holds and adds into its own C
        for i in range(q):
            for j in range(q):
                C_blk[i][j] += A_cur[i][j] @ B_cur[i][j]
                if verbose:
                    k = (i + j + r) % q
                    print(f"round {r+1}: P({i},{j}) did A_{i}_{k} @ B_{k}_{j}")

        if r < q - 1:
            # a moves left 1
            A_cur = [[A_cur[i][(j + 1) % q] for j in range(q)] for i in range(q)]
            # b moves up 1
            B_cur = [[B_cur[(i + 1) % q][j] for j in range(q)] for i in range(q)]

    C = assemble(C_blk, q)
    return C[:n, :n]                # drop padding


if __name__ == "__main__":
    rng = np.random.default_rng(0)

    A = rng.random((6, 6)); B = rng.random((6, 6))
    print("--- q=3 trace on a 6x6 ---")
    C = cannon(A, B, 3, verbose=True)
    print("matches A @ B:", np.allclose(C, A @ B), "\n")

    for n, q in [(100, 2), (100, 4), (100, 5), (100, 3), (101, 4), (256, 4)]:
        A = rng.random((n, n)); B = rng.random((n, n))
        ok = np.allclose(cannon(A, B, q), A @ B)
        print(f"N={n:<4} q={q} ({q*q:>2} workers): {'PASS' if ok else 'FAIL'}")