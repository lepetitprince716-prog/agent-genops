"""How much of every pixel along an outline belongs to the thing. After Levin, Lischinski and Weiss 2008, a closed-form solution to natural image matting."""
from __future__ import annotations

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

_EVEN = 1e-5
_ROUNDS = 400
_ENOUGH = 2e-4


def solved(colours: np.ndarray, known: np.ndarray, said: np.ndarray, sure: np.ndarray) -> np.ndarray:
    """The cover of the pixels where `known` is false. `said` is the best guess for every pixel and `sure` how much it counts, 0 where nobody knows."""
    from scipy import sparse
    from scipy.ndimage import binary_dilation
    from scipy.sparse.linalg import LinearOperator, cg

    open_ = ~known
    if not open_.any():
        return said
    height, width = known.shape
    middle = binary_dilation(open_, np.ones((3, 3)))[1:-1, 1:-1]
    numbers = np.arange(height * width).reshape(height, width)
    windows = sliding_window_view(numbers, (3, 3))[middle].reshape(-1, 9)
    seen = colours.reshape(-1, 3).astype(np.float64)[windows]
    mean = seen.mean(1, keepdims=True)
    away = seen - mean
    spread = np.linalg.inv(np.einsum("nki,nkj->nij", away, away) / 9 + np.eye(3) * (_EVEN / 9))
    weights = (1 + np.einsum("nki,nij,nlj->nkl", away, spread, away)) / 9
    used, place = np.unique(windows, return_inverse=True)
    place = place.reshape(windows.shape)
    count = len(used)
    rows, columns = np.repeat(place, 9, 1).ravel(), np.tile(place, (1, 9)).ravel()
    alike = sparse.csr_matrix((weights.ravel(), (rows, columns)), (count, count))
    laplace = sparse.diags(np.asarray(alike.sum(1)).ravel()) - alike
    guess, unknown = said.ravel()[used].astype(np.float64), open_.ravel()[used]
    inside, border = laplace[unknown][:, unknown], laplace[unknown][:, ~unknown]
    pull = sure.ravel()[used][unknown].astype(np.float64)
    matrix = (inside + sparse.diags(pull)).tocsr()
    right = pull * guess[unknown] - border @ guess[~unknown]
    steady = 1 / np.maximum(matrix.diagonal(), 1e-9)
    found, _ = cg(matrix, right, x0=guess[unknown], rtol=_ENOUGH, maxiter=_ROUNDS, M=LinearOperator(matrix.shape, lambda vector: vector * steady))
    result = said.copy().ravel()
    result[used[unknown]] = np.clip(found, 0, 1)
    return result.reshape(height, width).astype(np.float32)
