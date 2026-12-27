"""Compare moving and settled CAD outlines around the intake's shoulder.

Run python tools/parts/check_zoom.py docs/parts.html in a Python environment
with NumPy and Playwright installed. Requires Chrome with WebGL 2.
"""
from pathlib import Path
import sys

import numpy as np
from playwright.sync_api import sync_playwright


def capture(page):
    pixels = page.evaluate("""() => {
      draw();
      const w=canvas.width, h=canvas.height, k=scale*zoom*w/canvas.clientWidth;
      const half=Math.min(Math.floor(h/2),Math.floor(10*k));
      const size=2*half, bytes=new Uint8Array(size*size*4);
      gl.readPixels(Math.floor(w/2)-half,Math.floor(h/2)-half,size,size,
                    gl.RGBA,gl.UNSIGNED_BYTE,bytes);
      if(gl.getError())throw Error('WebGL readback failed');
      const ink=[];
      for(let i=3;i<bytes.length;i+=4)if(bytes[i]>110)ink.push(i>>2);
      return [size,ink];
    }""")
    size, ink = pixels
    mask = np.zeros((size, size), dtype=bool)
    mask.flat[ink] = True
    return mask


def check(page):
    page.wait_for_selector('#surfaceState[data-ready=true]')
    page.evaluate("""() => {
      switchMode(2);
      angle=[65,0];
      origin=[34.86,0,22.86];
    }""")
    errors = []
    for level in [1.25, 1.75, 2.6, 3.5, 5, 8, 12]:
        page.evaluate('value=>{zoom=value}', level)
        live = capture(page)
        page.evaluate('surfaceView.refine()')
        page.wait_for_selector('#surfaceState[data-ready=true]')
        assert page.locator('#surfaceState').get_attribute('data-refined') == 'true'
        reference = capture(page)
        # Leave a narrow guard band for subpixel placement and the chord
        # error of the interactive mesh. Larger streaks are false edges.
        margin = max(4, round(.65*level))
        padded = np.pad(reference, margin)
        span = 2*margin+1
        wide = np.lib.stride_tricks.sliding_window_view(padded, span, axis=1).any(-1)
        near = np.lib.stride_tricks.sliding_window_view(wide, span, axis=0).any(-1)
        stray = np.count_nonzero(live & ~near)
        print(f'{level}x  live {live.sum()}  settled {reference.sum()}  stray {stray}', flush=True)
        if not reference.any() or not .90 < live.sum()/reference.sum() < 1.10 or stray > 12:
            errors.append(level)
    if errors:
        raise ValueError(f'Check the flange at zoom {errors}')


if __name__ == '__main__':
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel='chrome', headless=True)
        page = browser.new_page(viewport={'width': 1210, 'height': 870})
        page.goto(Path(sys.argv[1]).resolve().as_uri()+'#design/1')
        check(page)
        browser.close()
