"""V79 local smoke test; V169 opt-in, read-only WebKit source acceptance on its PR."""
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
import json
import os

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
            page.wait_for_function("document.getElementById('live-drift').dataset.state")
            page.wait_for_function("document.getElementById('source-check-summary').dataset.state")
            assert page.locator("#private-form-status").inner_text()=="Avstängd – ingen extern hämtning."
            # Single direct-source acceptance probe for the V169 PR; normal CI
            # remains offline. Never retain or publish the external results.
            if engine.name=="webkit" and width==390 and (os.getenv("GITHUB_HEAD_REF")=="v173-private-matchfacts" or os.getenv("V169_REAL_SOURCE_CHECK")=="1"):
                source=page.evaluate("PRIVATE_FORM_SOURCE")
                requests=[]
                def direct(route):
                    requests.append(route.request.url)
                    route.continue_()
                page.route(source,direct)
                assert not requests
                page.locator("#private-form-toggle").click()
                page.wait_for_function("document.getElementById('private-form-status').textContent.includes('Källa hämtad') || document.getElementById('private-form-status').textContent.includes('misslyckades')",timeout=100000)
                assert "Källa hämtad" in page.locator("#private-form-status").inner_text(),page.locator("#private-form-status").inner_text()
                assert len(requests)==1,requests
                assert page.evaluate("""() => {
                    const state=JSON.parse(localStorage.getItem(PRIVATE_FORM_KEY));
                    return state.enabled===true && privateFormValid(state.doc,Date.now()) &&
                        Object.keys(state.doc.teams).length===92 && !('raw' in state.doc);
                }""")
                print("V169 real WebKit read-only:",page.locator("#private-form-status").inner_text(),flush=True)
                page.reload()
                page.wait_for_function("document.getElementById('private-form-status').textContent.includes('Källa hämtad')")
                assert len(requests)==1,"Unexpected repeat request within 24h"
                page.locator("#private-form-toggle").click()
                assert page.locator("#private-form-status").inner_text()=="Avstängd – ingen extern hämtning."
                assert page.evaluate("localStorage.getItem(PRIVATE_FORM_KEY)===null")
                page.unroute(source,direct)
            assert page.evaluate("""() => {
                const cutoff="2026-12-11",now=Date.parse(cutoff+"T12:00:00Z");
                let lines=[PRIVATE_FORM_HEADER];
                for(const [tier,n] of [[1,20],[2,24],[3,24],[4,24]]){
                    let teams=Array.from({length:n},(_,i)=>"Tier "+tier+" Club "+i);
                    for(let day=1;day<=5;day++){
                        for(let i=0;i<n/2;i++)lines.push(["2026-12-0"+day,"2026/2027",teams[i],teams[n-1-i],"2-1",2,1,"League",tier,"H",0].join(","));
                        teams.splice(1,0,teams.pop());
                    }
                }
                const doc=privateFormParse(lines.join("\\n"),cutoff);doc.fetched_at=new Date(now).toISOString();
                if(!privateFormValid(doc,now)||doc.rows!==230||Object.keys(doc.teams).length!==92)return false;
                const teams=Object.keys(doc.teams).slice(0,26),s={matches:Array.from({length:13},(_,i)=>({number:i+1,home:teams[i*2],away:teams[i*2+1]}))};
                if(privateFormCoverage(s,doc,now)?.count!==26||!privateFormCoverage(s,doc,now+86400000)?.stale)return false;
                let rejected=false;try{privateFormParse([...lines,lines[1]].join("\\n"),cutoff);}catch{rejected=true;}
                return rejected&&privateTeamKey("West Ham")===privateTeamKey("West Ham United")&&privateTeamKey("Bristol City")!==privateTeamKey("Bristol Rovers")&&privateFormCoverage({...s,matches:Array(13).fill(s.matches[0])},doc,now)===null;
            }""")
            assert page.locator("#private-cup-status").inner_text()=="Avstängd – ingen extern hämtning."
            assert page.evaluate("""() => {
                const cutoff="2026-12-12",now=Date.parse(cutoff+"T12:00:00Z");
                const a="2026-12-10,2026/2027,Café,A,1-0,1,0,,,,FA Cup,Round 1,,,,H";
                const b="2026-12-01,2026/2027,Café,B,1-1,1,1,,,,EFL Cup,Round 2,,,,D";
                const future="2026-12-12,2026/2027,Café,C,1-0,1,0,,,,FA Cup,Round 1,,,,H";
                const d=privateCupParse([PRIVATE_CUP_HEADER,a,b,future].join("\\n"),cutoff);
                d.fetched_at=new Date(now).toISOString();
                let duplicate=false;
                try{privateCupParse([PRIVATE_CUP_HEADER,a,a].join("\\n"),cutoff);}catch{duplicate=true;}
                return duplicate&&privateCupValid(d,now)&&d.rows===2&&d.teams.cafe.n7===1&&d.teams.cafe.n14===2&&d.teams.cafe.last==="2026-12-10"&&!d.teams.c;
            }""")
            if engine.name=="webkit" and width==390 and os.getenv("GITHUB_HEAD_REF")=="v173-private-matchfacts":
                source=page.evaluate("PRIVATE_CUP_SOURCE")
                requests=[]
                def direct_cup(route):
                    requests.append(route.request.url)
                    route.continue_()
                page.route(source,direct_cup)
                page.locator("#private-cup-toggle").click()
                page.wait_for_function("document.getElementById('private-cup-status').textContent.includes('Källa hämtad') || document.getElementById('private-cup-status').textContent.includes('misslyckades')",timeout=100000)
                assert "Källa hämtad" in page.locator("#private-cup-status").inner_text(),page.locator("#private-cup-status").inner_text()
                assert len(requests)==1,requests
                assert page.evaluate("""() => {
                    const state=JSON.parse(localStorage.getItem(PRIVATE_CUP_KEY));
                    return state.enabled===true && privateCupValid(state.doc,Date.now()) && !('raw' in state.doc);
                }""")
                print("V173 real WebKit cup research:",page.locator("#private-cup-status").inner_text(),flush=True)
                page.reload()
                page.wait_for_function("document.getElementById('private-cup-status').textContent.includes('Källa hämtad')")
                assert len(requests)==1
                page.locator("#private-cup-toggle").click()
                assert page.locator("#private-cup-status").inner_text()=="Avstängd – ingen extern hämtning."
                assert page.evaluate("localStorage.getItem(PRIVATE_CUP_KEY)===null")
                page.unroute(source,direct_cup)
            assert page.evaluate("""async () => {
                const encoder=new TextEncoder(),header=PRIVATE_FORM_HEADER;
                const current="2026-12-01,2026/2027,Café,A,1-0,1,0,League,1,H,0";
                const old="2025-12-01,2025/2026,B,C,0-0,0,0,League,1,D,0";
                const current2="2026-12-02,2026/2027,D,E,1-1,1,1,League,2,D,0";
                const bytes=encoder.encode("\\uFEFF"+header+"\\r\\n"+old+"\\r\\n"+current+"\\r\\n"+current2);
                const stream=new ReadableStream({start(c){for(let i=0;i<bytes.length;i+=7)c.enqueue(bytes.slice(i,i+7));c.close();}});
                const filtered=await privateFormReadStream(new Response(stream),"2026/2027");
                if(filtered!==[header,current,current2].join("\\n"))return false;
                let invalid=false;
                try{await privateFormReadStream(new Response("wrong header\\n"+current),"2026/2027");}catch{invalid=true;}
                return invalid;
            }""")
            assert page.evaluate("""() => {
                const now=Date.parse('2026-12-10T12:00:00Z'),obs=new Date(now-10*60000).toISOString(),close=new Date(now+48*3600000).toISOString(),made=new Date(now-60000).toISOString();
                const s={draw_number:1,sha256:'hash',observed_at_utc:obs,reg_close_time:close};
                const op={schema:'v108-v112-operational-integrity-v1',generated_at:made,run_id:'1',run_attempt:'1'};
                const rows=['market','form','results','alternative','xg','squad','experts','cups'].map((id,i)=>({id,state:i===0?'complete':'unknown',count:i===0?13:null,total:i===0?13:null}));
                const source={...op,schema:'v113-v122-source-quality-v1',draw_number:1,source_snapshot_sha256:'hash',observed_at:obs,reg_close_time:close,source_checklist:{schema:'v158-source-checklist-v1',status:'current_check',rows,all_complete:true}};
                return sourceChecklist(s,source,op,now).state==='gaps' &&
                  sourceChecklist(s,source,op,now).summary.startsWith('1/8') &&
                  sourceChecklist(s,{...source,run_id:'wrong'},op,now).state==='unknown' &&
                  sourceChecklist(s,source,op,now+121*60000).state==='stale' &&
                  sourceChecklist(s,source,op,now+121*60000).rows.length===8 &&
                  scheduleEvidence({schema:'v91-actions-evidence-v1',status:'observed',generated_at:made,latest_scheduled_created_at:new Date(now-180*60000).toISOString()},now).includes('Ingen ny schemakörning styrkt') &&
                  scheduleEvidence(null,now).includes('saknas');
            }""")
            assert page.evaluate("""() => {
                const now=Date.parse('2026-12-10T12:00:00Z'),obs=new Date(now-10*60000).toISOString(),close=new Date(now+48*3600000).toISOString(),made=new Date(now-60000).toISOString();
                const s={schema:'stryktipslabbet-live-snapshot-v7',draw_number:1,sha256:'hash',observed_at_utc:obs,reg_close_time:close,matches:Array.from({length:13},(_,i)=>({number:i+1,home:'Home '+i,away:'Away '+i,odds:[2,3,4],streck:[50,25,25]}))};
                const a={draw_number:1,source_snapshot_sha256:'hash',observed_at:obs,reg_close_time:close,generated_at:made};
                const q={...a,schema:'v74-round-readiness-v1',status:'reviewed_with_gaps',market_ready:true,aligned_matches:13,complete_matches:4};
                const c={...a,schema:'v41-weekly-cycle-v1',status:'reviewed_with_gaps'};
                const op={schema:'v108-v112-operational-integrity-v1',generated_at:made,run_id:'1',run_attempt:'1',collectors:{stryktipset:{status:'saved'}}};
                const v={...a,schema:'v113-v122-source-quality-v1',run_id:'1',run_attempt:'1',collection_receipts:{stryktipset:{collector_status:'saved',status:'observations_match_run_window',matching_observations:1}}};
                return liveDrift(s,q,c,op,v,now).state==='gaps' &&
                  liveDrift(s,q,c,op,v,now+121*60000).state==='blocked' &&
                  liveDrift(s,q,c,op,{...v,run_id:'2'},now).state==='unknown' &&
                  liveDrift(s,q,c,{...op,collectors:{stryktipset:{status:'fetch_error'}}},v,now).state==='blocked' &&
                  liveDrift(s,q,c,op,null,now).state==='unknown' &&
                  liveDrift(s,q,c,op,v,now+49*3600000).state==='closed' &&
                  liveDrift({...s,matches:Array(13).fill(s.matches[0])},q,c,op,v,now).state==='unknown' &&
                  snapshotClock({...s,observed_at_utc:new Date(now-61*60000).toISOString(),reg_close_time:new Date(now+12*3600000).toISOString()},now).state==='stale';
            }""")
            if page.locator("#source-check-list details").count():
                panel=page.locator("#source-check-list details").first
                panel.locator("summary").click()
                assert panel.get_attribute("open") is not None
                assert "Senaste försök:" in panel.locator("p").inner_text()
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
