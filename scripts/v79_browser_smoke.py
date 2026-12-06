"""V79 browser smoke test on actual static Pages build, no external traffic."""
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
import json

root=Path(".site").resolve()
server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root)))
thread=Thread(target=server.serve_forever,daemon=True);thread.start()
url=f"http://127.0.0.1:{server.server_port}"
snap=json.loads((root/"data/latest.json").read_text()) if (root/"data/latest.json").is_file() else {}
try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for width,height in ((320,700),(390,844),(1280,900)):
            page=browser.new_page(viewport={"width":width,"height":height},is_mobile=width<500,has_touch=width<500)
            page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(url+"/") else route.abort())
            errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            def fit():
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),f"horizontal overflow {width} {page.url}"
            page.goto(url+"/index.html");page.wait_for_function("document.getElementById('change-status').textContent !== 'Läser förändringsrapport…'")
            fit()
            page.get_by_role("navigation").get_by_role("link",name="Matcher",exact=True).click()
            page.wait_for_function("document.getElementById('round-status').textContent !== 'Läser senaste verifierade kupong…'")
            if len(snap.get("matches",[]))==13:
                assert page.locator(".matchcard").count()==13
                page.locator(".matchcard summary").first.click()
                assert page.locator(".matchcard").first.get_attribute("open") is not None
                assert page.locator(".matchcard .matrix").first.is_visible()
            fit()
            page.get_by_role("navigation").get_by_role("link",name="Laboratorium",exact=True).click()
            assert page.locator(".labgroup").count()==3
            assert page.locator(".labgroup section").count()==17
            page.goto(url+"/laboratorium.html#v49-v51-experiment")
            assert page.locator("#v49-v51-experiment").is_visible()
            fit()
            assert not errors,errors
            print(f"V79 browser {width}x{height}: navigation, match cards, research fragment and width OK")
            page.close()
        browser.close()
finally:
    server.shutdown()
