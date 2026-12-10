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
        for engine,width,height in ((pw.chromium,320,700),(pw.chromium,390,844),(pw.chromium,1280,900),(pw.webkit,390,844)):
            browser=engine.launch()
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
                page.locator(".matchcard").nth(12).wait_for(state="visible")
                assert page.locator(".matchcard").count()==13
                # The previous overflow-only check missed the iPhone screenshot bug.
                measures=page.locator(".matchhead").evaluate_all("""heads=>heads.map(h=>{const t=h.querySelector(".match-title"),n=h.querySelector(".match-number"),s=h.querySelector(".match-status");const a=h.getBoundingClientRect(),b=t.getBoundingClientRect(),c=n.getBoundingClientRect(),d=s.getBoundingClientRect();return {width:a.width,title:b.width,height:b.height,line:parseFloat(getComputedStyle(t).lineHeight),numberLeft:c.left,titleLeft:b.left,statusTop:d.top,titleBottom:b.bottom}})""")
                for m in measures:
                    assert m["title"]>=m["width"]*(.65 if width<600 else .45),m
                    assert m["height"]<=m["line"]*4+1,m
                    assert m["numberLeft"]<m["titleLeft"],m
                    if width<600:assert m["statusTop"]>=m["titleBottom"]-1,m
                page.locator(".matchcard summary").first.click()
                assert page.locator(".matchcard").first.get_attribute("open") is not None
                assert page.locator(".matchcard .matrix").first.is_visible()
            fit()
            page.get_by_role("navigation").get_by_role("link",name="Laboratorium",exact=True).click()
            assert page.locator(".labgroup").count()==3
            assert page.locator(".labgroup section").count()==17
            page.goto(url+"/laboratorium.html#v49-v51-experiment")
            page.locator("#v49-v51-experiment").wait_for(state="visible",timeout=10000)
            assert page.locator("#v49-v51-experiment").locator("xpath=ancestor::details[contains(@class,'labgroup')]").get_attribute("open") is not None
            page.locator("#v93-quality").scroll_into_view_if_needed()
            page.locator("#v93-quality summary").first.wait_for(state="visible")
            assert page.locator("#v93-quality summary").count()==5
            page.locator("#v112-operations").scroll_into_view_if_needed()
            page.locator("#v112-operations summary").first.wait_for(state="visible")
            assert page.locator("#v112-operations summary").count()==4
            page.locator("#v122-source-quality").scroll_into_view_if_needed()
            page.locator("#v122-source-quality summary").first.wait_for(state="visible")
            assert page.locator("#v122-source-quality > div > details").count()==4
            page.locator("#v122-source-quality summary").filter(has_text="League One och League Two").wait_for(state="visible")
            page.locator("#v150-release").scroll_into_view_if_needed()
            page.locator("#v150-release summary").first.wait_for(state="visible")
            assert page.locator("#v150-release > div > details").count()==4
            fit()
            assert not errors,errors
            print(f"V85 {engine.name} {width}x{height}: title geometry, navigation and width OK")
            page.close()
            browser.close()
finally:
    server.shutdown()
