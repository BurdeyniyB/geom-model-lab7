import base64
from nicegui import ui
import ifs

SIZE = 900  # розмір растра з точками, px
MAX_PTS, MAX_STAGES = 3_000_000, 13
data = {'pts': None, 'ids': None, 'lo': None, 'hi': None}  # останній результат випадкової гри
st = {'run': False, 't': 0.0}  # анімація побудови: чи йде і на якому вона етапі (0…1)
fields = []  # (поле, значення за замовчуванням) — для кнопки «Скинути (вар. 4)»
resetting = False
NAMES = {'black': 'Чорний', 'map': 'За перетворенням (T1 / T2)', 'density': 'Щільність точок'}
HEX = ['#1e6fd9', '#ff8f00', '#2e9e3e', '#d81b8c']  # ті самі кольори, що й ifs.PALETTE


def val(f):
    return float(f.value or 0)


def ival(f, lo, hi):
    """Ціле значення поля в межах [lo; hi]: 2^k копій на етапі k — без межі сервер вичерпав би пам'ять."""
    return int(min(max(val(f), lo), hi))


def rows():
    """Таблиця коефіцієнтів з полів: рядок [a, b, d, e, c, f, p] на кожне перетворення."""
    return [[val(r[c]) for c in ifs.COLS] for r in cells]


def regenerate(*_):
    """Нова випадкова гра з поточними коефіцієнтами та кількістю точок; рамка — за отриманими точками."""
    if resetting:
        return
    R = rows()
    err = ifs.problem(R)
    if err:
        ui.notify(err, type='warning')
        return
    data['pts'], data['ids'] = ifs.chaos_game(R, ival(n_pts, 1000, MAX_PTS))
    data['lo'], data['hi'] = ifs.bbox(data['pts'])
    for lbl, r, p in zip(info_lbls, R, ifs.probabilities(R)):
        det, sigma = ifs.info(r)
        lbl.text = f'|det| = {det:.4f} (площа копії),  σ = {sigma:.3f},  p = {p:.4f}'
    render()


def view():
    """Квадрат виду: центр рамки + зсув, половина сторони = половина рамки / масштаб."""
    lo, hi = data['lo'], data['hi']
    return (lo + hi) / 2 + [val(ox), val(oy)], (hi - lo).max() / 2 / max(val(zoom), 1e-3)


def path(pts):
    return 'M' + ' L'.join(f'{x:.4f} {-y:.4f}' for x, y in pts) + ' Z'  # −y: вісь y екрана — вниз


def render(*_):
    if resetting or data['pts'] is None:
        return
    (cx, cy), h = view()
    t = st['t'] if st['run'] else 1.0
    out = []
    if method.value == 'chaos':
        n = len(data['pts'])
        k = max(1, int(round(n ** t)))  # під час анімації кількість точок росте від 1 до n у геометричній прогресії
        img = ifs.raster(data['pts'][:k], data['ids'][:k], (cx, cy), h, SIZE, color.value, len(cells))
        b64 = base64.b64encode(ifs.png(img)).decode()
        out.append(f'<image href="data:image/png;base64,{b64}" x="{cx - h}" y="{-cy - h}" width="{2 * h}" '
                   f'height="{2 * h}" style="image-rendering:pixelated"/>')
        status = f'{k:,} з {n:,} точок'.replace(',', ' ')
    else:
        lo, hi = data['lo'], data['hi']
        square = [[lo[0], lo[1]], [hi[0], lo[1]], [hi[0], hi[1]], [lo[0], hi[1]]]  # стартова фігура — рамка
        K = ival(n_stages, 0, MAX_STAGES)
        k = int(round(t * K))
        polys, pid = ifs.stages(rows(), square, k)
        for j in range(len(cells)):
            fill = '#000' if color.value == 'black' else HEX[j % len(HEX)]
            d = ' '.join(path(p) for p in polys[pid == j])
            out.append(f'<path d="{d}" fill="{fill}" fill-opacity=".75" stroke="{fill}" stroke-width=".5" '
                       f'vector-effect="non-scaling-stroke"/>')
        big = max(ifs.info(r)[1] for r in rows()) ** k  # найбільша копія зменшена щонайменше в σ^k разів
        status = f'етап {k} з {K}: {len(polys)} копій рамки, найбільша — до {big:.0%} розміру'
    if show_axes.value:  # осі координат світу
        ax = (f'<path d="M{cx - h} 0 H{cx + h} M0 {-cy - h} V{-cy + h}" stroke="#bbb" stroke-width="1" '
              f'stroke-dasharray="6 4" vector-effect="non-scaling-stroke"/>')
        lbl = (f'<text x="{cx + h * .93}" y="{-h * .02}" font-size="{h / 28}" fill="#999">x</text>'
               f'<text x="{h * .015}" y="{-cy - h * .85}" font-size="{h / 28}" fill="#999">y</text>')
        out += [ax, lbl]  # поверх растра: його білий фон інакше закрив би осі
    canvas.set_content(f'<svg viewBox="{cx - h} {-cy - h} {2 * h} {2 * h}" '
                       f'style="width:100%;height:100vh;background:#fff" font-family="Arial">{"".join(out)}</svg>')
    lo, hi = data['lo'], data['hi']
    legend = ' · синій — T1, оранжевий — T2' if color.value == 'map' else ''
    caption.text = (f'IFS «Дракон» · {status} · рамка x ∈ [{lo[0]:.2f}; {hi[0]:.2f}], '
                    f'y ∈ [{lo[1]:.2f}; {hi[1]:.2f}]{legend}')


def toggle_anim():
    st['run'], st['t'] = not st['run'], 0.0
    anim_btn.text = 'Стоп' if st['run'] else 'Показати побудову'
    render()


def tick():
    """Кадр анімації побудови: t росте на 1/40 за кадр; у випадковій грі додаються точки, у детермінованій — етапи."""
    if not st['run']:
        return
    st['t'] = min(1.0, st['t'] + 1 / 40)
    render()
    if st['t'] >= 1:
        toggle_anim()


def reset():
    global resetting
    if st['run']:
        toggle_anim()
    resetting = True
    for f, v in fields:
        f.value = v
    resetting = False
    regenerate()


def num(label, value, **kw):
    f = ui.number(label, value=value, **kw).props('dense outlined hide-bottom-space').classes('w-full')
    fields.append((f, value))
    return f


def group(title):
    c = ui.card().props('flat bordered').classes('w-full gap-2')
    with c:
        ui.label(title).classes('font-bold')
    return c


ui.query('.nicegui-content').classes('p-0 gap-0')
ui.add_css('input[type=number]{-moz-appearance:textfield} '
           'input[type=number]::-webkit-inner-spin-button{-webkit-appearance:none}')  # більше місця для цифр
with ui.row().classes('w-full no-wrap gap-0'):
    with ui.element('div').classes('relative flex-grow min-w-0'):
        canvas = ui.html('', sanitize=False).classes('w-full')
        caption = ui.label('').classes('absolute left-4 top-3 text-sm text-grey-8')
    with ui.column().classes('w-[380px] shrink-0 h-screen overflow-auto p-3 gap-2 bg-grey-2'):
        ui.label('Варіант 4 · IFS-фрактал «Дракон»').classes('font-bold')
        ui.label("x' = a·x + b·y + c,   y' = d·x + e·y + f,   перетворення обирається з імовірністю p") \
            .classes('text-xs')
        cells, info_lbls = [], []
        for i, row in enumerate(ifs.DRAGON):
            with group(f'Перетворення T{i + 1}'):
                r = dict(zip(ifs.COLS, row))
                with ui.grid(columns=3).classes('w-full gap-2'):
                    fs = {c: num(c, r[c], step=.01, format='%.6g') for c in ('a', 'b', 'c', 'd', 'e', 'f')}
                with ui.grid(columns=3).classes('w-full gap-2 items-center'):
                    fs['p'] = num('p', r['p'], step=.01, min=0, format='%.6g')
                    info_lbls.append(ui.label('').classes('text-xs col-span-2'))
                cells.append(fs)
                for f in fs.values():
                    f.on_value_change(regenerate)
        with group('Побудова'):
            method = ui.select({'chaos': 'Випадкова гра (точки)', 'stages': 'Детермінований (етапи)'},
                               value='chaos', label='Алгоритм IFS', on_change=render) \
                .props('dense outlined').classes('w-full')
            fields.append((method, 'chaos'))
            with ui.grid(columns=2).classes('w-full gap-2'):
                n_pts = num('Точок (випадкова гра)', 200_000, min=1000, max=MAX_PTS, step=50_000, format='%d')
                n_stages = num('Етапів (детермінований)', 8, min=0, max=MAX_STAGES, step=1, format='%d')
            n_pts.on_value_change(regenerate)
            n_stages.on_value_change(render)
            with ui.grid(columns=2).classes('w-full gap-2'):
                ui.button('Перебудувати', on_click=regenerate).props('no-caps')
                anim_btn = ui.button('Показати побудову', on_click=toggle_anim).props('no-caps')
        with group('Відображення'):
            color = ui.select(NAMES, value='map', label='Колір', on_change=render) \
                .props('dense outlined').classes('w-full')
            fields.append((color, 'map'))
            with ui.grid(columns=3).classes('w-full gap-2'):
                zoom = num('Масштаб', 1, min=.1, step=.5, format='%g')
                ox = num('Зсув X', 0, step=.5, format='%g')
                oy = num('Зсув Y', 0, step=.5, format='%g')
            for f in (zoom, ox, oy):
                f.on_value_change(render)
            show_axes = ui.checkbox('Осі координат', value=True, on_change=render)
            fields.append((show_axes, True))
        ui.button('Скинути (вар. 4)', on_click=reset).props('no-caps').classes('w-full')

ui.timer(0.1, tick)
regenerate()
ui.run(host='127.0.0.1', port=8087, show=False, reload=False, title='Lab7')
