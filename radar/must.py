"""A proof that no gentler crash exists, by asking who has to fail.

Measure moves so that a move's size is its plain length. A borrower with pull `a` fails once a·y reaches 1. Suppose some move smaller than g
breaks enough debt. Whoever is out of reach of every such move can be crossed off. If the target cannot be met without a borrower,
that borrower has to fail. All who have to fail satisfy a·y >= 1, and so does any average q of their pulls: q·y >= 1. So the move lies in a small
cap: longer than 1/|q| that way and shorter than g. The cap puts more borrowers out of reach, which makes more of the rest necessary, which
shrinks the cap. When this stalls, take one borrower and try both answers: fails, or does not. A branch dies when its cap is empty or too
little debt is left. If every branch dies, no move smaller than g exists. Any average gives a true cap, so rounding in
the search for a good one cannot spoil the proof.
"""
from __future__ import annotations

import numba
import numpy as np

SLACK = 1e-9  # far more than the rounding in any sum here


@numba.njit(cache=True)
def average(pull, who, share, rounds, tight):
    """Move `share` towards the average of the pulls in `who` that is nearest zero. Returns that average."""
    d = pull.shape[1]
    q = np.zeros(d)
    for i in who:
        for k in range(d):
            q[k] += share[i] * pull[i, k]
    for _ in range(rounds):
        lo, hi, a, b = np.inf, -np.inf, -1, -1
        for i in who:
            x = 0.0
            for k in range(d):
                x += pull[i, k] * q[k]
            if x < lo:
                lo, a = x, i
            if share[i] > 0 and x > hi:
                hi, b = x, i
        size = (q * q).sum()
        if a == b or hi - lo <= tight * size:
            break
        gap = 0.0
        for k in range(d):
            gap += (pull[b, k] - pull[a, k]) ** 2
        step = min(share[b], (hi - lo) / gap)
        share[a] += step
        share[b] -= step
        for k in range(d):
            q[k] += step * (pull[a, k] - pull[b, k])
    return q


@numba.njit(cache=True)
def probe(pull, debt, live, way, best, need):
    """Where along one direction the target is reached, if that is closer than `best`."""
    far, owed = np.empty(len(live)), np.empty(len(live))
    n, total = 0, 0.0
    for i in live:
        p = 0.0
        for k in range(len(way)):
            p += pull[i, k] * way[k]
        if p * best > 1:
            far[n], owed[n] = 1 / p, debt[i]
            total += debt[i]
            n += 1
    if total < need:
        return best
    total = 0.0
    for i in np.argsort(far[:n]):
        total += owed[i]
        if total >= need:
            return far[i]
    return best


@numba.njit(cache=True)
def most(along, length, h, g):
    """The largest a·y over the cap: every y no longer than g that goes at least h in one direction. `along` is the part of `a` in that direction."""
    if g * along >= h * length:
        return g * length
    return along * h + np.sqrt(max(length * length - along * along, 0.0)) * np.sqrt(max(g * g - h * h, 0.0))


@numba.njit(cache=True)
def settle(pull, debt, need, eps, best, at, root, low, stop):
    """Finish every branch. Returns the best size, its direction, how many branches it took and whether all of them are done."""
    n, d = pull.shape
    length = np.sqrt((pull * pull).sum(1))
    # 0 open, 1 has to fail, 2 crossed off
    stack = [(np.zeros(n, np.int8), np.zeros(n))]
    seen = 0
    while stack:
        state, share = stack.pop()
        seen += 1
        if seen > stop:
            return best, at, seen, False
        q, h, dead = np.zeros(d), 0.0, False
        while True:
            g = best * (1 - eps) * (1 + SLACK)
            size = np.sqrt((q * q).sum())
            h = 1 / size if size > 0 else 0.0
            if h > g:
                dead = True
                break
            left = 0.0
            for i in range(n):
                if state[i] == 2:
                    continue
                reach = g * length[i]
                if size > 0:
                    along = 0.0
                    for k in range(d):
                        along += pull[i, k] * q[k]
                    reach = most(along / size, length[i], h, g)
                if reach * (1 + SLACK) < 1:
                    if state[i] == 1:
                        dead = True
                        break
                    state[i] = 2
                else:
                    left += debt[i]
            if dead or left < need:
                dead = True
                break
            new = False
            for i in range(n):
                if state[i] == 0 and left - debt[i] < need * (1 - SLACK):
                    state[i] = 1
                    new = True
            who = np.flatnonzero(state == 1)
            if not len(who) or not new and size > 0:
                break
            if share.sum() == 0:
                share[who[np.argmin(length[who])]] = 1.0
            q = average(pull, who, share, 300, 1e-6)
        if dead:
            continue
        live = np.flatnonzero(state != 2)
        if h == 0:
            for i in live:
                for k in range(d):
                    q[k] += debt[i] * pull[i, k]
        size = np.sqrt((q * q).sum())
        way = q / size
        got = probe(pull, debt, live, way, best, need)
        if got < best and (root @ (way * got)).min() >= low:
            best, at = got, way
        # Ask about the borrower whose answer changes most: a lot of debt, and hard to reach from where the cap is.
        top, pick = -1.0, -1
        for i in live:
            if state[i] == 0:
                x = 0.0
                for k in range(d):
                    x += pull[i, k] * way[k]
                score = min(debt[i], left - need) / (left - need + 1e-300) * (max(1 - x * max(h, g * 0.5), 0.0) + 0.02)
                if score > top:
                    top, pick = score, i
        if pick < 0:
            # Everybody left has to fail, so the shortest move that breaks them all is the answer here.
            q = average(pull, who, share, 100_000, 1e-10)
            size = np.sqrt((q * q).sum())
            got = probe(pull, debt, live, q / size, best, need)
            if got < best and (root @ (q / size * got)).min() >= low:
                best, at = got, q / size
            if 1 / size > best * (1 - eps) * (1 + SLACK):
                continue
            return best, at, seen, False
        no, yes = state.copy(), state.copy()
        no[pick], yes[pick] = 2, 1
        stack.append((yes, share.copy()))
        stack.append((no, share.copy()))
    return best, at, seen, True


def pin(weights, debt, root, target, far, move, low, eps=5e-5, stop=50_000):
    """Start from a known crash. Returns the best size, its move, a size that nothing can beat (0 if it gave up) and the branches used.

    `root` turns a direction into price moves, and no price may fall below `low`. The size that nothing can beat ignores that limit, so it holds with it too."""
    margin = weights.sum(1)
    live = margin > 0
    pull = np.ascontiguousarray(-(weights[live, :-1] @ root) / margin[live, None])
    near = np.linalg.norm(pull, axis=1) * far * (1 + 1e-6) >= 1
    pull, owed = np.ascontiguousarray(pull[near]), np.ascontiguousarray(debt[live][near])
    start = np.linalg.solve(root, move) / far
    best, at, seen, done = settle(pull, owed, target, eps, far, start, np.ascontiguousarray(root), low, stop)
    return best, best * (root @ at), best * (1 - eps) if done else 0.0, seen
