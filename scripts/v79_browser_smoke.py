"""V79 browser smoke test on actual static Pages build, no external traffic."""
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
            assert page.evaluate("""() => {
                const now=Date.parse("2026-12-12T10:00:00Z");
                const matches=Array.from({length:13},(_,i)=>({number:i+1,home:"Home "+i,away:"Away "+i}));
                const snap={draw_number:123,observed_at_utc:"2026-12-12T07:00:00Z",reg_close_time:"2026-12-12T14:59:00Z",matches};
                const draw={drawNumber:123,productName:"Stryktipset",productId:1,drawState:"Open",regCloseTime:snap.reg_close_time,
                  drawEvents:matches.map(m=>({eventNumber:m.number,match:{participants:[{type:"home",name:m.home},{type:"away",name:m.away}],matchStart:"2026-12-12T15:00:00Z"},odds:{one:"2,05",x:3,two:4},svenskaFolket:{one:50,x:25,two:25}}))};
                const valid=directMarketParse({draw},snap,now);
                if(valid.rows.length!==13||valid.rows[0].odds[0]!==2.05)return false;
                const rejects=d=>{try{directMarketParse({draw:d},snap,now);return false;}catch{return true;}};
                const duplicate=structuredClone(draw);duplicate.drawEvents[1].eventNumber=1;
                const swapped=structuredClone(draw);swapped.drawEvents[0].match.participants[0].name="Other";
                const bad=structuredClone(draw);bad.drawEvents[0].svenskaFolket.one=100;
                const started=structuredClone(draw);started.drawEvents[0].match.matchStart="2026-12-12T09:00:00Z";
                return rejects(duplicate)&&rejects(swapped)&&rejects(bad)&&rejects(started)&&rejects({...draw,drawState:"Closed"})&&rejects({...draw,drawNumber:124});
            }""")
            if engine.name=="webkit" and width==390 and os.getenv("GITHUB_HEAD_REF")=="v172-live-source-fallback":
                source=page.evaluate("DIRECT_MARKET_BASE")+str(snap["draw_number"])
                page.route(source,lambda route:route.continue_())
                probe=page.evaluate("""async s => {
                    const d=await directMarketDownload(s);
                    return {draw:d.draw_number,rows:d.rows.length,observed_at:d.observed_at};
                }""",snap)
                assert probe["draw"]==snap["draw_number"] and probe["rows"]==13,probe
                print("V172 real WebKit direct-source verification:",probe,flush=True)
                page.unroute(source)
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
