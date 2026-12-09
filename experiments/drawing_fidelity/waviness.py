"""Measure surface waviness of a STEP model directly on the CAD surface (no mesh, no rendering).
Rays are shot at fine height steps toward the part; the hit distance along a vertical line should
be a smooth curve. Waviness = how far the hits stray from a smooth fit of themselves (micrometres).
Usage: python waviness.py model.step"""
import sys
import numpy as np
import cadquery as cq
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.gp import gp_Lin, gp_Pnt, gp_Dir
from scipy.interpolate import UnivariateSpline


def hits(shape, x, y0, direction, zs):
    it = IntCurvesFace_ShapeIntersector(); it.Load(shape.wrapped, 1e-7)
    out = []
    for z in zs:
        it.Perform(gp_Lin(gp_Pnt(x, y0, z), gp_Dir(*direction)), 0, 100)
        out.append(min((it.WParameter(i) for i in range(1, it.NbPnt() + 1)), default=np.nan) if it.IsDone() else np.nan)
    return np.array(out)


def wave(zs, d, window):
    """High-pass: residual from a cubic Savitzky-Golay fit over a 3 mm window. Ripples shorter than
    ~3 mm (what the eye reads as waves) remain; the overall shape is removed."""
    from scipy.signal import savgol_filter
    ok = ~np.isnan(d) & (zs >= window[0]) & (zs <= window[1])
    v = d[ok]
    step = zs[1] - zs[0]
    r = v - savgol_filter(v, int(3.0 / step) | 1, 3)
    r = r[30:-30]                       # filter edges
    return float(np.sqrt(np.mean(r ** 2)) * 1000), float(np.max(np.abs(r)) * 1000)


if __name__ == "__main__":
    shape = cq.importers.importStep(sys.argv[1]).val()
    zs = np.arange(0.5, 30.5, 0.05)
    lines = {"head front, X=+1.5": (1.5, -25, (0, 1, 0), (16.5, 29.5)),
             "head side +X, Y=-4": (25, -4.0, (-1, 0, 0), (17.5, 29.0)),
             "ridge back, X=+3": (3.0, 25, (0, -1, 0), (19.0, 27.0)),
             "stem side, Y=6.6": (25, 6.6, (-1, 0, 0), (8.0, 14.0))}
    for name, (a, b, dirn, win) in lines.items():
        x, y0 = (a, b) if dirn[1] else (a, b)
        if dirn[0]:
            it_x, it_y = a, b
        d = hits(shape, a, b, dirn, zs)
        rms, mx = wave(zs, d, win)
        print(f"{name:22s} waviness rms {rms:6.1f} um, max {mx:6.1f} um  (Z {win[0]}-{win[1]})")
