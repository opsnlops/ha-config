"""Explain predictable device color conversions without loosening other checks."""
from math import dist

# CIE xy primaries for the Hue families used in this inventory.
GAMUTS = {
    "B": ((.675, .322), (.409, .518), (.167, .04)),
    "C": ((.6915, .3083), (.17, .7), (.1532, .0475)),
}
MODELS = {"LCT007": "B", "LCA005": "C", "LCA003": "C", "LCE001": "C", "LCT024": "C"}


def closest(point, triangle):
    """Project out-of-gamut points onto the nearest edge of the triangle."""
    edges = list(zip(triangle, triangle[1:] + triangle[:1]))
    candidates = []
    signs = []
    for (x, y), (xx, yy) in edges:
        dx, dy = xx - x, yy - y
        px, py = point[0] - x, point[1] - y
        signs.append(dx * py - dy * px)
        t = max(0, min(1, (dx * px + dy * py) / (dx * dx + dy * dy)))
        candidates.append((x + t * dx, y + t * dy))
    if min(signs) >= 0 or max(signs) <= 0:
        return point
    return min(candidates, key=lambda p: dist(p, point))


def white_xy(mired):
    """Approximate Planckian locus in CIE 1931 xy for 1667–25000 K."""
    if not 40 <= mired <= 599:
        return None
    v = mired / 1000
    if v >= .25:
        x = -.2661239*v**3 - .2343589*v**2 + .8776956*v + .179910
    else:
        x = -3.0258469*v**3 + 2.1070379*v**2 + .2226347*v + .240390
    if v >= 1000/2222:
        y = -1.1063814*x**3 - 1.3481102*x**2 + 2.18555832*x - .20219683
    elif v >= .25:
        y = -.9549476*x**3 - 1.37418593*x**2 + 2.09137015*x - .16748867
    else:
        y = 3.081758*x**3 - 5.8733867*x**2 + 3.75112997*x - .37001483
    return x, y


def conversion(goal, actual, model):
    """Return an explanation only for a tightly matched alternative encoding."""
    if "color" not in actual:
        return None
    xy = actual["color"]["x"], actual["color"]["y"]
    if "color" in goal and model in MODELS:
        wanted = goal["color"]["x"], goal["color"]["y"]
        gamut = MODELS[model]
        projected = closest(wanted, GAMUTS[gamut])
        if max(abs(x-y) for x, y in zip(wanted, xy)) > .002 and dist(projected, xy) <= .0001:
            return f"Hue gamut {gamut} boundary"
    if "color_temp" in goal and "color_temp" not in actual:
        projected = white_xy(goal["color_temp"])
        if projected and dist(projected, xy) <= .002:
            return "White temperature stored as XY"
    return None
