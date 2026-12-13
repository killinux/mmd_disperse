"""The pictures the 1-bit dither and the ASCII look are made from (1.41, compositor.py): 3.6's compositor has no pixel
coordinates, so they come as images the size of the render, made with numpy once and packed into the .blend:

* the Bayer threshold: an 8 x 8 ordered-dither matrix tiled over the picture (each block of BLOCK pixels one cell), a
  pixel is light where the picture is brighter than it;
* the ASCII cells: in each square cell of CELL pixels (from the picture's corner, as the pixelated picture's blocks
  are), the place in the cell (R: across, already divided by the number of glyphs; G: up; B: 1, as the UV pass has
  it, or Map UV shows nothing) and the glyph atlas: GLYPHS
  from dark to light drawn in a 5 x 7 bitmap font, side by side; the Map UV node looks a glyph up there by the
  cell's brightness (its number / GLYPHS added to R);
* the sweep: 0 at the bottom left corner to 1 at the top right, the band the look shows in runs across it."""

import bpy
import numpy as np

BAYER = "MMDD Dither Threshold"
CELLS = "MMDD ASCII Cells"
ATLAS = "MMDD ASCII Glyphs"
BLOCK = 2  # the dither's pixels are this many render pixels across
CELL = 12  # an ASCII character's cell is this many render pixels across (1080 x 1920 is 90 x 160 of them)
SWEEP = "MMDD Look Sweep"
GLYPHS = " .-:+=%*#@"  # (by how much of the cell each inks: from blank to dense)
# a 5 x 7 bitmap of each glyph, rows top down
FONT = {
    " ": ["00000"] * 7,
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "=": ["00000", "00000", "11111", "00000", "11111", "00000", "00000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    "*": ["00000", "10101", "01110", "11111", "01110", "10101", "00000"],
    "#": ["01010", "01010", "11111", "01010", "11111", "01010", "01010"],
    "%": ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    "@": ["01110", "10001", "10111", "10101", "10111", "10000", "01111"],
}


def bayer(n=8):
    """The n x n ordered-dither (Bayer) matrix, thresholds (k + 0.5) / n^2."""
    m = np.zeros((1, 1), dtype=np.int64)
    while m.shape[0] < n:
        m = np.block([[4 * m, 4 * m + 2], [4 * m + 3, 4 * m + 1]])
    return (m + 0.5) / float(n * n)


def threshold_pixels(width, height, block=BLOCK):
    m = bayer(8)
    ys = (np.arange(height) // block) % 8
    xs = (np.arange(width) // block) % 8
    return m[np.ix_(ys, xs)].astype(np.float32)


def cell_pixels(width, height, cell=CELL):
    """(u / GLYPHS, v) inside each character cell, u and v 0 .. 1 (v up, as images are stored bottom row first)."""
    u = ((np.arange(width) % cell) + 0.5) / cell / len(GLYPHS)
    v = ((np.arange(height) % cell) + 0.5) / cell
    return np.broadcast_to(u[None, :], (height, width)), np.broadcast_to(v[:, None], (height, width))


def sweep_pixels(width, height):
    """0 at the bottom left corner to 1 at the top right (bottom row first)."""
    x = np.arange(width) / max(width - 1, 1)
    y = np.arange(height) / max(height - 1, 1)
    return (0.5 * (x[None, :] + y[:, None])).astype(np.float32)


def atlas_pixels(scale=8):
    """GLYPHS side by side, each 5 x 7 dots drawn in a square of 8 x 8 dots (a margin round it), `scale` pixels a dot;
    bottom row first."""
    side = 8 * scale
    out = np.zeros((side, side * len(GLYPHS)), dtype=np.float32)
    for k, ch in enumerate(GLYPHS):
        for r, row in enumerate(FONT[ch]):
            for c, bit in enumerate(row):
                if bit == "1":
                    y0 = side - (r + 1 + 1) * scale  # (a dot of margin at the top; bottom row first)
                    x0 = k * side + int(1.5 * scale) + c * scale
                    out[y0:y0 + scale, x0:x0 + scale] = 1.0
    return out


def _image(name, width, height, pixels_rgba):
    img = bpy.data.images.get(name)
    if img is not None and tuple(img.size) != (width, height):
        bpy.data.images.remove(img)
        img = None
    if img is None:
        img = bpy.data.images.new(name, width, height, alpha=True, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"  # (first: changing it afterwards makes a generated image anew, blank)
    img.pixels.foreach_set(pixels_rgba.astype(np.float32).ravel())
    img.update()
    img.file_format = "OPEN_EXR"  # (packed as floats: the cells' places need more than 8 bits)
    img.pack()
    return img


def ensure_images(width, height):
    """(threshold, cells, atlas, sweep) images for a picture `width` x `height` (made again when the size changed)."""
    t = threshold_pixels(width, height)
    rgba = np.stack([t, t, t, np.ones_like(t)], axis=-1)
    thr = _image(BAYER, width, height, rgba)
    u, v = cell_pixels(width, height)
    # (B 1: the Map UV node takes a UV picture's third channel as how much shows, as in the UV pass)
    rgba = np.stack([u, v, np.ones_like(u), np.ones_like(u)], axis=-1)
    cells = _image(CELLS, width, height, rgba)
    a = atlas_pixels()
    rgba = np.stack([a, a, a, np.ones_like(a)], axis=-1)
    atlas = _image(ATLAS, a.shape[1], a.shape[0], rgba)
    g = sweep_pixels(width, height)
    rgba = np.stack([g, g, g, np.ones_like(g)], axis=-1)
    sweep = _image(SWEEP, width, height, rgba)
    return thr, cells, atlas, sweep


def remove_images():
    for name in (BAYER, CELLS, ATLAS, SWEEP):
        img = bpy.data.images.get(name)
        if img is not None and img.users == 0:
            bpy.data.images.remove(img)
