"""Orbit, pause, pan and zoom without any mesh upload or worker dispatch.

Run python tools/parts/check_orbit.py docs/parts.html with Playwright and Chrome.
"""
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright


def check(page, source):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""{
      const log=window.activity={mesh:0,strips:0,buffers:0,textures:0,frames:0};
      const post=Worker.prototype.postMessage;
      Worker.prototype.postMessage=function(q,...args){
        if(q.res)log.mesh++;
        if(q.y0!=null)log.strips++;
        return post.call(this,q,...args);
      };
      const proto=WebGL2RenderingContext.prototype;
      for(const [key,fn] of [['buffers','bufferData'],['textures','texImage2D'],
                            ['frames','drawElements'],['frames','drawArrays']]){
        const method=proto[fn];
        proto[fn]=function(...args){log[key]++;return method.apply(this,args)};
      }
    }""")
    page.goto(source.split("#")[0]+"#design/966")
    ready = "#surfaceState[data-ready=true]"
    page.wait_for_selector(ready)
    page.wait_for_timeout(300)
    assert page.evaluate("activity.mesh>0 && !activity.strips && liveView.stats.builds===1")
    for i in [966, 1, 4]:
        page.evaluate("n=>requestDesign(n-1)", i)
        page.wait_for_selector(ready)
        page.wait_for_timeout(150)
        start = page.evaluate("activity")
        page.mouse.move(410, 360)
        page.mouse.down()
        for x, y in [(505, 430), (405, 300), (340, 340)]:
            page.mouse.move(x, y, steps=8)
            page.wait_for_timeout(180)
        page.mouse.up()
        page.keyboard.down("Shift")
        page.mouse.down()
        page.mouse.move(404, 390, steps=5)
        page.mouse.up()
        page.keyboard.up("Shift")
        page.mouse.wheel(0, -180)
        page.wait_for_timeout(450)
        stop = page.evaluate("activity")
        assert page.evaluate("gl.getError()===gl.NO_ERROR && zoom>1 && $('angle').value==='Orbit'")
        print(i, {k: stop[k]-v for k, v in start.items()}, flush=True)
        assert stop['frames'] > start['frames']
        assert all(stop[k] == start[k] for k in start if k != 'frames')
    page.evaluate("requestDesign(965)")
    page.wait_for_selector(ready)
    before = page.evaluate("liveView.stats.builds")
    page.evaluate("""()=>{const bar=$('amount');bar.value=+bar.max*.8;
                   bar.dispatchEvent(new Event('input'))}""")
    page.wait_for_selector(ready)
    assert page.evaluate("liveView.stats.builds") == before+1
    assert page.evaluate("!activity.strips")
    page.locator("#surfaceState").click()
    page.wait_for_selector("#surfaceState[data-refined=true]")
    assert page.evaluate("activity.strips>0")
    before = page.evaluate("activity")
    page.mouse.move(470, 400)
    page.mouse.down()
    page.mouse.move(520, 445, steps=6)
    page.mouse.up()
    page.wait_for_timeout(450)
    assert page.locator("#surfaceState").get_attribute("data-refined") == "false"
    after = page.evaluate("activity")
    assert all(after[k] == before[k] for k in before if k != 'frames')
    assert not errors, errors
    print("One edit rebuild. Manual refinement cleared on orbit with no new work.")


if __name__ == '__main__':
    path = sys.argv[1]
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        tab = browser.new_page(viewport={"width": 1320, "height": 870})
        check(tab, path if path.startswith("https://") else Path(path).resolve().as_uri())
        browser.close()
