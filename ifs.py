"""IFS-фрактал (система ітерованих функцій), варіант 4 — «Дракон».

Кожне перетворення системи — афінне стискання площини, яке обирається з імовірністю p:
    x' = a·x + b·y + c
    y' = d·x + e·y + f
Рядок коефіцієнтів — у порядку таблиці методички та example: [a, b, d, e, c, f, p].
У рядковій конвенції попередніх лаб [x', y', 1] = [x, y, 1] · M, де M = [[a, d, 0], [b, e, 0], [c, f, 1]].

Атрактор — єдина множина A, для якої A = T1(A) ∪ T2(A): фрактал складається зі своїх зменшених копій.
"""
import struct
import zlib
import numpy as np

DRAGON = [  # варіант 4, таблиця 1 методички
    [0.824074, 0.281482, -0.212346, 0.864198, -1.882290, -0.110607, 0.787473],
    [0.088272, 0.520988, -0.463889, -0.377778, 0.785360, 8.095795, 0.212527],
]
COLS = ['a', 'b', 'd', 'e', 'c', 'f', 'p']


def matrix(row):
    """Матриця 3×3 перетворення з рядка [a, b, d, e, c, f, p]."""
    a, b, d, e, c, f = row[:6]
    return np.array([[a, d, 0], [b, e, 0], [c, f, 1]], float)


def apply(pts, M):
    """[x', y'] для кожної точки: рядок [x, y, 1] множиться на матрицю M."""
    pts = np.asarray(pts, float)
    return (np.c_[pts.reshape(-1, 2), np.ones(pts.size // 2)] @ M)[:, :2].reshape(pts.shape)


def probabilities(rows):
    """Імовірності p, нормовані на суму 1 (якщо в таблиці сума трохи інша)."""
    p = np.array([r[6] for r in rows], float)
    return p / p.sum()


def info(row):
    """|det| — у скільки разів перетворення змінює площу; σ — найбільше розтягнення (σ < 1 — стискання)."""
    A = matrix(row)[:2, :2]
    return abs(np.linalg.det(A)), np.linalg.svd(A, compute_uv=False)[0]


def problem(rows):
    """Чому з такими коефіцієнтами атрактора немає (None — усе гаразд)."""
    p = np.array([r[6] for r in rows], float)
    if (p < 0).any() or p.sum() <= 0:
        return 'Імовірності p мають бути ≥ 0, а їхня сума — більша за 0'
    for i, r in enumerate(rows):
        if info(r)[1] >= 1:
            return f'Перетворення T{i + 1} не стискає площину (σ ≥ 1) — точки розлетяться'
    return None


def chaos_game(rows, n, chains=1000, warmup=100, seed=None):
    """Випадкова гра (як у example, але 1000 «гравців» одночасно, щоб numpy рахував швидко).

    Кожен гравець стартує з (0, 0); на кожному кроці випадково, з імовірностями p, обирає перетворення
    і застосовує його до своєї точки. Перші warmup кроків відкидаємо: за них точка «притягується» до
    атрактора (відстань до нього множиться щонайменше на σ < 1 на кожному кроці).
    Повертає точки (n, 2) і номер перетворення, що дало кожну точку (у якій зменшеній копії вона лежить)."""
    rng = np.random.default_rng(seed)
    M = np.stack([matrix(r) for r in rows])
    p = probabilities(rows)
    steps = -(-int(n) // chains)  # ділення з округленням угору
    xy = np.zeros((chains, 2))
    pts = np.empty((steps, chains, 2))
    ids = np.empty((steps, chains), int)
    for s in range(warmup + steps):
        k = rng.choice(len(rows), size=chains, p=p)        # кожен гравець обирає перетворення
        xy = np.einsum('ci,cij->cj', np.c_[xy, np.ones(chains)], M[k])[:, :2]  # [x, y, 1] · M_k
        if s >= warmup:
            pts[s - warmup], ids[s - warmup] = xy, k
    return pts.reshape(-1, 2)[:int(n)], ids.reshape(-1)[:int(n)]


def stages(rows, start, k):
    """Детермінований алгоритм: фігура → об'єднання її образів під усіма перетвореннями, k разів.
    Після k етапів маємо m^k зменшених копій стартової фігури (m — кількість перетворень).
    Номер копії — перетворення, застосоване останнім (у якій із m великих копій лежить шматок)."""
    Ms = [matrix(r) for r in rows]
    polys = np.asarray(start, float)[None]
    for _ in range(int(k)):
        polys = np.concatenate([apply(polys, M) for M in Ms])
    m = len(Ms)
    ids = np.repeat(np.arange(m), len(polys) // m) if k else np.zeros(1, int)
    return polys, ids


def bbox(pts, pad=0.04, min_size=1.0):
    """Рамка точок із полем pad. Якщо всі точки злилися в одну (наприклад, p2 = 0 — лишається тільки
    нерухома точка T1), рамку розширюємо до min_size, інакше вид збільшився б у мільйони разів."""
    lo, hi = pts.min(0), pts.max(0)
    grow = np.maximum(min_size - (hi - lo), 0) / 2
    lo, hi = lo - grow, hi + grow
    d = (hi - lo).max() * pad
    return lo - d, hi + d


# ---------- растеризація точок і PNG (без сторонніх бібліотек) ----------

PALETTE = np.array([[30, 111, 217], [255, 143, 0], [46, 158, 62], [216, 27, 140]], np.uint8)


def raster(pts, ids, center, half, size, mode, m=2):
    """Точки → RGB-зображення size×size. Вид — квадрат зі стороною 2·half навколо center.
    mode: 'black' — чорні точки; 'map' — колір перетворення, що дало точку; 'density' — щільність (log)."""
    x0, y1 = center[0] - half, center[1] + half
    col = ((pts[:, 0] - x0) / (2 * half) * size).astype(int)
    row = ((y1 - pts[:, 1]) / (2 * half) * size).astype(int)   # вісь y екрана направлена вниз
    ok = (col >= 0) & (col < size) & (row >= 0) & (row < size)
    cell = row[ok] * size + col[ok]
    img = np.full((size * size, 3), 255, np.uint8)
    if mode == 'map':
        counts = np.stack([np.bincount(cell[ids[ok] == j], minlength=size * size) for j in range(m)])
        hit = counts.sum(0) > 0
        img[hit] = PALETTE[counts[:, hit].argmax(0) % len(PALETTE)]  # колір копії, якій належить більшість точок
    else:
        cnt = np.bincount(cell, minlength=size * size)
        hit = cnt > 0
        if mode == 'density':
            t = (np.log1p(cnt[hit]) / np.log1p(cnt.max()))[:, None]
            img[hit] = ((1 - t) * [170, 200, 245] + t * [10, 30, 90]).astype(np.uint8)
        else:
            img[hit] = 0
    return img.reshape(size, size, 3)


def png(img):
    """Мінімальний PNG-кодер: заголовок, рядки з фільтром 0, стиснення zlib."""
    h, w, _ = img.shape
    raw = np.c_[np.zeros((h, 1), np.uint8), img.reshape(h, -1)].tobytes()

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


if __name__ == "__main__":
    assert problem(DRAGON) is None
    assert np.allclose(probabilities(DRAGON).sum(), 1)
    dets = [info(r)[0] for r in DRAGON]
    assert np.allclose(probabilities(DRAGON), np.array(dets) / sum(dets), atol=1e-3)  # p пропорційні площам копій
    assert all(info(r)[1] < 1 for r in DRAGON)
    # матриця дає ту саму формулу, що й у методичці
    a, b, d, e, c, f, _ = DRAGON[1]
    assert np.allclose(apply([[2.0, -3.0]], matrix(DRAGON[1])), [[a * 2 + b * -3 + c, d * 2 + e * -3 + f]])
    pts, ids = chaos_game(DRAGON, 200_000, seed=1)
    assert pts.shape == (200_000, 2) and set(np.unique(ids)) == {0, 1}
    assert abs((ids == 0).mean() - DRAGON[0][6]) < 0.01  # частка точок T1 ≈ p1
    # самоподібність: образи атрактора під T1 і T2 лежать на самому атракторі
    lo, hi = bbox(pts, 0)
    size = 300
    occ = raster(pts, ids, (lo + hi) / 2, (hi - lo).max() / 2 * 1.02, size, 'black')[..., 0] == 0
    for j in range(2):
        img = raster(apply(pts[::20], matrix(DRAGON[j])), ids[::20], (lo + hi) / 2, (hi - lo).max() / 2 * 1.02,
                     size, 'black')[..., 0] == 0
        assert (img & occ).sum() / img.sum() > 0.97
    # детермінований алгоритм: m^k копій, і вони стискаються до того самого атрактора
    sq = np.array([[lo[0], lo[1]], [hi[0], lo[1]], [hi[0], hi[1]], [lo[0], hi[1]]])
    polys, pid = stages(DRAGON, sq, 10)
    assert polys.shape == (2 ** 10, 4, 2) and len(pid) == 2 ** 10 and (pid[:512] == 0).all()
    centers = polys.mean(1)
    assert (centers.min(0) > lo - 1).all() and (centers.max(0) < hi + 1).all()
    assert problem([[1.2, 0, 0, 1.2, 0, 0, 1]]) and problem([[0.5, 0, 0, 0.5, 0, 0, -1]])
    # той самий результат, що й алгоритм example (один гравець, цикл по одній точці)
    rnd, x, y, seq = np.random.default_rng(5), 0.0, 0.0, []
    for i in range(100_020):
        a, b, d, e, c, f, _ = DRAGON[0] if rnd.random() <= DRAGON[0][6] else DRAGON[1]
        x, y = a * x + b * y + c, d * x + e * y + f
        if i >= 20:
            seq.append((x, y))
    A = raster(np.array(seq), np.zeros(len(seq), int), (lo + hi) / 2, (hi - lo).max() / 2 * 1.02, 150, 'black')
    B = raster(pts[:100_000], ids, (lo + hi) / 2, (hi - lo).max() / 2 * 1.02, 150, 'black')
    A, B = A[..., 0] == 0, B[..., 0] == 0
    assert (A & B).sum() / (A | B).sum() > 0.9  # збіг зайнятих пікселів
    # p2 = 0: працює лише T1, усі точки — у її нерухомій точці x* = (I − A)⁻¹·t, рамка не вироджується
    one = [DRAGON[0], DRAGON[1][:6] + [0.0]]
    P1, _ = chaos_game(one, 5000, seed=1)
    M1 = matrix(DRAGON[0])
    assert np.allclose(P1, np.linalg.solve(np.eye(2) - M1[:2, :2].T, M1[2, :2]), atol=1e-2)
    l1, h1 = bbox(P1)
    assert ((h1 - l1) >= 1).all()
    head = png(np.zeros((3, 4, 3), np.uint8))
    assert head[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack('>II', head[16:24]) == (4, 3)
    print('рамка:', np.round(lo, 3), np.round(hi, 3), '|det|:', np.round(dets, 4),
          'σ:', [round(float(info(r)[1]), 4) for r in DRAGON], 'ok')
