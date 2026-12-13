"""Reaction-diffusion patterns (1.41, 反应扩散斑纹): coral and maze lines grown by the Gray-Scott model on a small
periodic grid, once, kept as an image packed into the .blend (made again only when it is missing). The old outfit's
surface (materials._coral) samples it on its rest position, box-projected: thin lines come up ahead of the edge,
thicken and join into a sheet as it comes (the threshold falls with the distance to it).

Gray-Scott: two chemicals, u fed in and v eating it (u + 2v -> 3v), v dying away; with these feed and kill rates v
settles into stripes that branch and fill the plane (a maze; coral at the edge of a patch)."""

import bpy
import numpy as np

IMAGE = "MMDD Coral Pattern"
SIZE = 256
STEPS = 5000
FEED, KILL = 0.029, 0.057  # (a maze of stripes; 0.0545, 0.062 grows coral, 0.035, 0.065 spots)
DU, DV = 0.16, 0.08


def grow(size=SIZE, steps=STEPS, feed=FEED, kill=KILL, seed=7):
    """v of the Gray-Scott model after `steps` steps on a periodic `size` x `size` grid (float32, 0 .. ~0.4)."""
    rnd = np.random.default_rng(seed)
    u = np.ones((size, size), dtype=np.float32)
    v = np.zeros((size, size), dtype=np.float32)
    for _ in range(max(size // 10, 4)):  # (seeded in squares all over, so it fills evenly)
        cx, cy = rnd.integers(0, size, 2)
        r = int(rnd.integers(3, 8))
        ys = np.arange(cy - r, cy + r) % size
        xs = np.arange(cx - r, cx + r) % size
        u[np.ix_(ys, xs)] = 0.5
        v[np.ix_(ys, xs)] = 0.25
    v += 0.02 * rnd.random((size, size), dtype=np.float32)
    for _ in range(steps):
        lu = np.roll(u, 1, 0) + np.roll(u, -1, 0) + np.roll(u, 1, 1) + np.roll(u, -1, 1) - 4.0 * u
        lv = np.roll(v, 1, 0) + np.roll(v, -1, 0) + np.roll(v, 1, 1) + np.roll(v, -1, 1) - 4.0 * v
        uvv = u * v * v
        u += DU * lu - uvv + feed * (1.0 - u)
        v += DV * lv + uvv - (feed + kill) * v
    return v


def ensure_image():
    """The pattern as a grey image (v scaled to 0 .. 1), packed so it travels with the .blend."""
    img = bpy.data.images.get(IMAGE)
    if img is not None and tuple(img.size) == (SIZE, SIZE) and img.has_data:
        return img
    if img is None:
        img = bpy.data.images.new(IMAGE, SIZE, SIZE, alpha=False, float_buffer=False)
    elif tuple(img.size) != (SIZE, SIZE):
        img.scale(SIZE, SIZE)
    v = grow()
    v = (v - v.min()) / max(float(v.max() - v.min()), 1e-6)
    rgba = np.empty((SIZE, SIZE, 4), dtype=np.float32)
    rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = v
    rgba[..., 3] = 1.0
    img.colorspace_settings.name = "Non-Color"  # (first: changing it afterwards makes a generated image anew, blank)
    img.pixels.foreach_set(rgba.ravel())
    img.update()
    img.pack()
    img.use_fake_user = False
    return img
