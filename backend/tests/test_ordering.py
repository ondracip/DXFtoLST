import math
import random

from app.ordering import Item, Option, is_valid, optimize, sequence_cost


def _items(n, seed, with_prec=True):
    rnd = random.Random(seed)
    items = {}
    for i in range(n):
        opts = []
        for _ in range(rnd.choice([1, 2, 3])):
            p = (rnd.uniform(0, 500), rnd.uniform(0, 500))
            opts.append(Option(p, (p[0] + rnd.uniform(-3, 3), p[1] + rnd.uniform(-3, 3)), rnd.choice([0, 0, 15.0])))
        items[i] = Item(i, tuple(opts))
    if with_prec:
        # každá 7. kontura je "obrys" s 5 dětmi
        for p in range(0, n, 7):
            kids = tuple(c for c in range(p + 1, min(n, p + 6)))
            items[p] = Item(p, items[p].options, kids)
    return items


def _initial(items):
    # platné pořadí: děti (id vyšší) před rodiči, jinak podle id
    order = sorted(items, key=lambda i: (-1 if not items[i].before else 1, i))
    seq = [(i, 0) for i in order]
    assert is_valid(items, seq)
    return seq


def test_optimize_valid_and_not_worse():
    for seed in range(5):
        items = _items(60, seed)
        seq = _initial(items)
        base = sequence_cost((0, 0), items, seq)
        out = optimize((0, 0), items, seq, time_limit_s=2.0)
        assert is_valid(items, out)
        c = sequence_cost((0, 0), items, out)
        assert c <= base + 1e-6
        assert c < 0.6 * base          # náhodné pořadí lze výrazně zkrátit


def test_small_inputs_unchanged():
    items = _items(2, 1, with_prec=False)
    seq = [(0, 0), (1, 0)]
    assert optimize((0, 0), items, seq) == seq


def test_line_is_sorted():
    items = {i: Item(i, (Option((float(i * 10), 0.0), (float(i * 10), 0.0)),)) for i in range(12)}
    rnd = random.Random(3)
    ids = list(items)
    rnd.shuffle(ids)
    out = optimize((0, 0), items, [(i, 0) for i in ids], time_limit_s=2.0)
    assert math.isclose(sequence_cost((0, 0), items, out), 110.0, abs_tol=1e-6)
