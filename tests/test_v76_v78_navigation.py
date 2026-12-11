"""Static navigation regression tests; not a visual browser test."""
import unittest
from pathlib import Path
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
PANELS=("v73-v75-readiness","v70-v72-evidence","v67-v69-sensitivity","v64-v66-review","v61-v63-outcomes","v58-v60-review","v55-v57-review","v52-v54-profiles","v49-v51-experiment","v46-v48-depth","v43-v45-evidence","v42-validation","v41-cycle","v40-learning","v38-review","v36-review","v35-quality")
class Page(HTMLParser):
    def __init__(self,name):
        super().__init__();self.ids=[];self.hrefs=[];self.current=[]
        self.feed((ROOT/name).read_text(encoding="utf-8"))
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if "id" in a:self.ids.append(a["id"])
        if tag=="a" and "href" in a:self.hrefs.append(a["href"])
        if a.get("aria-current")=="page":self.current.append(a.get("href"))
class NavigationTests(unittest.TestCase):
    def test_all_research_panels_preserved(self):
        lab=Page("laboratorium.html");home=Page("index.html")
        for p in PANELS:
            self.assertEqual(lab.ids.count(p),1)
            self.assertNotIn(p,home.ids)
    def test_navigation_and_unique_ids(self):
        for name in ("index.html","matcher.html","laboratorium.html"):
            page=Page(name)
            self.assertEqual(page.current,["./"+name])
            self.assertEqual(len(page.ids),len(set(page.ids)))
            for link in ("./index.html","./matcher.html","./laboratorium.html","./veckans-analys.html"):
                self.assertIn(link,page.hrefs)
    def test_internal_page_and_fragment_links(self):
        for name in ("index.html","matcher.html","laboratorium.html"):
            for href in Page(name).hrefs:
                if not href.startswith("./"):continue
                target,_,frag=href[2:].partition("#")
                if target.endswith(".html"):
                    self.assertTrue((ROOT/target).is_file(),href)
                    if frag:self.assertIn(frag,Page(target).ids,href)
    def test_existing_model_controls_preserved(self):
        home=Page("index.html")
        for p in ("cards","details","matches","copy","status","dashDraw","dashClose","dashQuality","dashArchives","dashResult","live-drift","live-drift-detail","source-check-summary","source-check-list","schedule-evidence","private-form-toggle","private-form-status","private-form-rows"):
            self.assertIn(p,home.ids)
    def test_match_controls(self):
        page=Page("matcher.html")
        for p in ("round-status","filters","all","gaps","count","match-list"):self.assertIn(p,page.ids)
