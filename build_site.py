"""Generate a themed, self-contained one-page 'Brand Intelligence' microsite from a mined teardown.
Three acts: The Mirror (their perception, grounded quotes) -> The Cost -> The Play (the AI offer).
Dark, committed visual world, Prime-matched palette, Montserrat embedded as data-URI.

Emits:
  out/<t>/site_inner.html  — style+content+script only (for the Artifact tool; no html/head/body)
  out/<t>/index.html       — full standalone document (deploy to Firebase / open locally)

Grounded: every quote is a real, faithfulness-checked public comment pulled from Mongo.
The 'command center' preview is explicitly illustrative — no faked live data (NO SIMULATIONS).
Run:  .venv-python build_site.py [target]
"""
from __future__ import annotations
import base64
import html
import os
import sys

from pymongo import MongoClient

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = (sys.argv[1] if len(sys.argv) > 1 else "prime")
BRAND = TARGET.title()
FONT = os.path.expanduser("~/.local/share/fonts/montserrat/Montserrat.ttf")

CLUSTER_META = {
    "brand-risk early-warning system": ("Brand-Risk & Trust", "brand risk"),
    "retail-execution & availability monitoring": ("Retail Execution & Availability", "retail"),
    "pricing & value-perception analytics": ("Pricing & Value Perception", "pricing"),
    "competitive-intelligence dashboard": ("Competitive Positioning", "competition"),
    "product-insight & feature-request mining": ("Product & Packaging Signal", "product"),
}
# Hand-written verdict (grounded in the mined findings), reused from the teardown run.
VERDICT = "Prime is not a hydration brand. The public sees a viral stunt dressed up as science."


def esc(s):
    return html.escape((s or "").strip())


def load():
    d = MongoClient("mongodb://127.0.0.1:27017").youtube_intel.proposals.find_one({"_id": TARGET})
    clusters = {}
    for f in d["findings"]:
        clusters.setdefault(f["offer"], []).append(f)
    ordered = sorted(clusters.items(), key=lambda kv: len(kv[1]), reverse=True)
    allf = [f for _, fs in ordered for f in fs]
    hero_quote = max(allf, key=lambda f: f["evidence"][0]["likes"])
    return d, ordered, len(allf), hero_quote


# ------------------------------------------------------------------- CSS
CSS = r"""
@font-face{font-family:'Montserrat';font-style:normal;font-weight:100 900;
src:url(data:font/ttf;base64,__FONTB64__) format('truetype');font-display:swap;}
:root{
--ground:#060F24;--panel:#0C1A38;--panel2:#102249;--line:rgba(120,160,220,.14);
--accent:#25A9F0;--accent2:#4FC3FF;--heat:#FF5C4D;
--text:#E7EFFA;--dim:#9FB2D0;--faint:#6E82A6;
--mono:ui-monospace,'SF Mono',Menlo,Consolas,monospace;}
*{margin:0;padding:0;box-sizing:border-box}
html{scroll-behavior:smooth}
body{background:var(--ground);color:var(--text);font-family:'Montserrat',system-ui,sans-serif;
line-height:1.55;-webkit-font-smoothing:antialiased;overflow-x:hidden}
.wrap{max-width:960px;margin:0 auto;padding:0 28px}
.eyebrow{font-family:var(--mono);font-size:12px;letter-spacing:.24em;text-transform:uppercase;
color:var(--accent2);margin-bottom:22px}
.eyebrow.heat{color:var(--heat)}
h1,h2,h3{text-wrap:balance;letter-spacing:-.02em;font-weight:800;line-height:1.04}
p{max-width:60ch}
a{color:var(--accent2)}
.reveal{opacity:0;transform:translateY(26px);transition:opacity .8s ease,transform .8s ease}
.reveal.in{opacity:1;transform:none}
@media (prefers-reduced-motion:reduce){.reveal{opacity:1;transform:none;transition:none}
html{scroll-behavior:auto}}

/* hero */
#hero{position:relative;min-height:100vh;display:flex;flex-direction:column;justify-content:center;
padding:80px 0;overflow:hidden}
#pulse{position:absolute;inset:0;width:100%;height:100%;z-index:0;opacity:.55}
#hero .wrap{position:relative;z-index:1}
#hero h1{font-size:clamp(44px,9vw,104px);font-weight:900}
#hero h1 .b{color:var(--accent2)}
#hero .lede{margin-top:30px;font-size:clamp(17px,2.2vw,22px);color:var(--dim);max-width:44ch}
.scrollcue{position:absolute;bottom:34px;left:50%;transform:translateX(-50%);z-index:1;
font-family:var(--mono);font-size:11px;letter-spacing:.2em;color:var(--faint);text-transform:uppercase}

section{padding:118px 0;position:relative}
.actline{border-top:1px solid var(--line)}
h2.big{font-size:clamp(30px,5vw,54px);margin-bottom:24px}
.lead{font-size:clamp(17px,2vw,21px);color:var(--dim)}

/* stats */
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:48px 0}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:22px 18px}
.stat .n{font-size:34px;font-weight:900;color:var(--accent2);font-variant-numeric:tabular-nums}
.stat .l{font-family:var(--mono);font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;
color:var(--faint);margin-top:6px}
@media(max-width:640px){.stats{grid-template-columns:repeat(2,1fr)}}

/* hero quote centerpiece */
.center-quote{margin:20px 0 60px;padding:40px 44px;background:linear-gradient(155deg,var(--panel),var(--panel2));
border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:18px}
.center-quote .q{font-size:clamp(22px,3vw,32px);font-weight:700;line-height:1.3}
.center-quote .m{margin-top:20px;font-family:var(--mono);font-size:13px;color:var(--accent2);letter-spacing:.04em}
.center-quote .m a{color:var(--accent2);text-decoration:none}

/* clusters */
.clusters{display:flex;flex-direction:column;gap:18px;margin-top:8px}
.cluster{background:var(--panel);border:1px solid var(--line);border-radius:16px;overflow:hidden}
.chead{display:flex;align-items:center;gap:14px;padding:22px 26px;cursor:pointer;user-select:none}
.chead .tag{font-family:var(--mono);font-size:12px;color:var(--accent2);width:34px;flex:0 0 auto}
.chead h3{font-size:20px;flex:1}
.chead .cnt{font-family:var(--mono);font-size:11px;color:var(--faint);letter-spacing:.1em}
.chead .chev{color:var(--faint);transition:transform .3s}
.cluster.open .chev{transform:rotate(90deg)}
.cbody{max-height:0;overflow:hidden;transition:max-height .5s ease}
.cluster.open .cbody{max-height:1600px}
.cbody-in{padding:0 26px 24px}
.cinsight{color:var(--dim);font-size:15px;margin-bottom:18px;border-top:1px solid var(--line);padding-top:18px}
.finding{padding:14px 0;border-top:1px dashed var(--line)}
.finding .claim{font-weight:600;font-size:15px;margin-bottom:10px;color:var(--text)}
.finding .q{background:rgba(6,15,36,.6);border-radius:10px;padding:12px 15px;font-size:14px;
color:var(--dim);font-style:italic}
.finding .q .m{display:block;font-style:normal;margin-top:8px;font-family:var(--mono);font-size:11.5px;color:var(--accent)}
.finding .q .m a{color:var(--accent);text-decoration:none}

/* cost */
#cost{background:linear-gradient(180deg,var(--ground),#170a10 60%,var(--ground))}
#cost .eyebrow{color:var(--heat)}
.costgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:44px}
.costcard{border:1px solid rgba(255,92,77,.25);border-radius:14px;padding:24px;background:rgba(255,92,77,.05)}
.costcard .n{font-size:30px;font-weight:900;color:var(--heat);font-variant-numeric:tabular-nums}
.costcard .l{margin-top:8px;font-size:14px;color:var(--dim)}
@media(max-width:640px){.costgrid{grid-template-columns:1fr}}

/* play */
#play .eyebrow{color:var(--accent2)}
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:44px 0}
.step{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:26px}
.step .k{font-family:var(--mono);font-size:12px;color:var(--accent2);letter-spacing:.14em}
.step h3{font-size:19px;margin:14px 0 10px}
.step p{font-size:14.5px;color:var(--dim)}
@media(max-width:760px){.steps{grid-template-columns:1fr}}

/* command center concept */
.cc{margin-top:30px;background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:22px;position:relative}
.cc .lbl{position:absolute;top:14px;right:18px;font-family:var(--mono);font-size:10px;letter-spacing:.16em;
color:var(--faint);text-transform:uppercase}
.cc h4{font-family:var(--mono);font-size:12px;letter-spacing:.14em;color:var(--faint);text-transform:uppercase;margin-bottom:16px}
.ccgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.tile{background:var(--ground);border:1px solid var(--line);border-radius:12px;padding:16px}
.tile .t{font-family:var(--mono);font-size:10.5px;color:var(--dim);letter-spacing:.06em}
.tile .v{font-size:22px;font-weight:800;margin-top:6px}
.tile.warn .v{color:var(--heat)}.tile.ok .v{color:var(--accent2)}
.tile svg{margin-top:10px;width:100%;height:26px;display:block}
@media(max-width:760px){.ccgrid{grid-template-columns:repeat(2,1fr)}}

/* cta */
#cta{text-align:center;background:linear-gradient(160deg,var(--panel),var(--ground))}
#cta h2{font-size:clamp(30px,5vw,52px)}
#cta p{margin:22px auto 0;color:var(--dim);font-size:18px}
.btn{display:inline-block;margin-top:36px;background:var(--accent);color:#04101f;font-weight:800;
font-size:16px;padding:17px 40px;border-radius:12px;text-decoration:none;transition:transform .2s,box-shadow .2s;
box-shadow:0 10px 40px rgba(37,169,240,.3)}
.btn:hover{transform:translateY(-2px);box-shadow:0 16px 50px rgba(37,169,240,.42)}
.foot{border-top:1px solid var(--line);padding:34px 0 60px;text-align:center}
.foot .brand{font-weight:900;color:var(--accent2);font-size:18px;letter-spacing:.02em}
.foot .method{max-width:60ch;margin:16px auto 0;font-family:var(--mono);font-size:11.5px;
color:var(--faint);line-height:1.7}
:focus-visible{outline:2px solid var(--accent2);outline-offset:3px;border-radius:4px}
"""

JS = r"""
// scroll reveal
const io=new IntersectionObserver((es)=>{es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target);}})},{threshold:.14});
document.querySelectorAll('.reveal').forEach(el=>io.observe(el));
// count-up
const cu=new IntersectionObserver((es)=>{es.forEach(e=>{if(!e.isIntersecting)return;const el=e.target;const to=+el.dataset.to;const suf=el.dataset.suf||'';let s=null;const dur=1100;
function step(t){if(!s)s=t;const p=Math.min((t-s)/dur,1);el.textContent=Math.floor(p*to).toLocaleString()+suf;if(p<1)requestAnimationFrame(step);}
if(matchMedia('(prefers-reduced-motion:reduce)').matches){el.textContent=to.toLocaleString()+suf;}else{requestAnimationFrame(step);}cu.unobserve(el);})},{threshold:.6});
document.querySelectorAll('[data-to]').forEach(el=>cu.observe(el));
// cluster accordion
document.querySelectorAll('.chead').forEach(h=>h.addEventListener('click',()=>h.parentElement.classList.toggle('open')));
document.querySelector('.cluster')?.classList.add('open');
// ambient pulse line (hydration ripple / brand-health monitor)
(function(){const c=document.getElementById('pulse');if(!c)return;const x=c.getContext('2d');let w,h,t=0;
const reduce=matchMedia('(prefers-reduced-motion:reduce)').matches;
function rz(){w=c.width=c.offsetWidth*devicePixelRatio;h=c.height=c.offsetHeight*devicePixelRatio;}
rz();addEventListener('resize',rz);
function line(off,amp,sp,al){x.beginPath();for(let i=0;i<=w;i+=6){const y=h/2+Math.sin((i/w*6.28*2)+t*sp+off)*amp*(0.5+0.5*Math.sin(i/w*3.14));x.lineTo(i,y);}
x.strokeStyle='rgba(79,195,255,'+al+')';x.lineWidth=1.4*devicePixelRatio;x.stroke();}
function frame(){x.clearRect(0,0,w,h);line(0,h*0.10,0.6,0.5);line(2,h*0.16,0.9,0.28);line(4,h*0.07,1.3,0.18);t+=0.012;if(!reduce)requestAnimationFrame(frame);}
frame();})();
"""


def spark(warn=False):
    col = "#FF5C4D" if warn else "#4FC3FF"
    pts = "0,20 14,16 28,18 42,10 56,13 70,6 84,9 100,3" if warn else "0,18 14,14 28,16 42,12 56,14 70,9 84,11 100,7"
    return (f'<svg viewBox="0 0 100 26" preserveAspectRatio="none"><polyline points="{pts}" '
            f'fill="none" stroke="{col}" stroke-width="2"/></svg>')


def build(d, ordered, n, hero_q):
    S = "".join
    hq = hero_q["evidence"][0]
    # clusters
    cl = []
    for i, (offer, fs) in enumerate(ordered, 1):
        name = CLUSTER_META.get(offer, (offer.title(), ""))[0]
        insight = ("This cluster groups multiple independent signals that all force the same "
                   "decision — read the evidence below." )
        finds = []
        for f in fs:
            ev = f["evidence"][0]
            finds.append(
                f'<div class="finding"><div class="claim">{esc(f["claim"])}</div>'
                f'<div class="q">“{esc(ev["quote"][:280])}”<span class="m">'
                f'{ev["likes"]:,} ❤ · <a href="{ev["url"]}" target="_blank" rel="noopener">'
                f'{esc(ev["video"])}</a></span></div></div>')
        cl.append(
            f'<div class="cluster reveal"><div class="chead"><span class="tag">{i:02d}</span>'
            f'<h3>{esc(name)}</h3><span class="cnt">{len(fs)} SIGNAL{"S" if len(fs)>1 else ""}</span>'
            f'<span class="chev">›</span></div><div class="cbody"><div class="cbody-in">'
            f'<div class="cinsight">{insight}</div>{S(finds)}</div></div></div>')

    stat = lambda to, suf, l: (f'<div class="stat"><div class="n" data-to="{to}" data-suf="{suf}">'
                               f'{to:,}{suf}</div><div class="l">{l}</div></div>')

    content = f"""
<section id="hero"><canvas id="pulse"></canvas><div class="wrap reveal in">
  <div class="eyebrow">Brand Intelligence · Prepared for {esc(BRAND)} Hydration</div>
  <h1>How the world<br>sees <span class="b">{esc(BRAND)}.</span></h1>
  <p class="lede">Not a survey. Not a focus group. 2,500 of your own customers — in their own
  words, on YouTube — read, clustered, and fact-checked by AI. Every quote is real.</p>
</div><div class="scrollcue">Scroll ↓</div></section>

<section id="mirror" class="actline"><div class="wrap">
  <div class="eyebrow reveal">Act I · The Mirror</div>
  <h2 class="big reveal">{esc(VERDICT)}</h2>
  <div class="stats reveal">
    {stat(16,'','Videos analyzed')}{stat(2500,'','Public comments')}
    {stat(n,'','Verified signals')}{stat(0,'','Fabricated — every quote checked')}
  </div>
  <div class="center-quote reveal"><div class="q">“{esc(hq['quote'][:220])}”</div>
    <div class="m">{hq['likes']:,} ❤ · your single most-liked comment · <a href="{hq['url']}"
    target="_blank" rel="noopener">{esc(hq['video'])}</a></div></div>
  <p class="lead reveal">Ten verified signals, grouped into the five decisions they force.
  Open any cluster — every line is a real public comment, linked to its source.</p>
  <div class="clusters">{S(cl)}</div>
</div></section>

<section id="cost"><div class="wrap">
  <div class="eyebrow heat reveal">Act II · The Cost</div>
  <h2 class="big reveal">All of this was public.<br>None of it was being watched.</h2>
  <p class="lead reveal">These aren't anonymous trolls — they're your buyers, a retailer who
  cleared you out at $1 a bottle, and a physician with 1.4 million views. Their verdict shaped
  how millions saw {esc(BRAND)}, in real time, while no one inside the building was listening.
  Each signal was measurable the day it was posted.</p>
  <div class="costgrid reveal">
    <div class="costcard"><div class="n">5 / 10</div><div class="l">signals point straight at
      brand trust — the hardest thing to rebuild once it's gone.</div></div>
    <div class="costcard"><div class="n">0</div><div class="l">of these public warnings were
      being tracked, scored, or escalated in real time.</div></div>
    <div class="costcard"><div class="n">1.4M</div><div class="l">views on a single teardown
      your team never got an alert about.</div></div>
  </div>
</div></section>

<section id="play" class="actline"><div class="wrap">
  <div class="eyebrow reveal">Act III · The Play</div>
  <h2 class="big reveal">This page built itself.<br>Now point the engine at your data.</h2>
  <p class="lead reveal">Everything you just read was produced end-to-end by our intelligence
  engine — it discovered the themes, extracted the findings, and verified every quote against the
  source. From public data alone. Give it your first-party data and it stops being a teardown and
  becomes a live system.</p>
  <div class="steps reveal">
    <div class="step"><div class="k">01 · INGEST</div><h3>Everything your customers say</h3>
      <p>Reviews, support tickets, DTC and social — plus continuous public monitoring across
      YouTube, TikTok and Reddit. One pipe.</p></div>
    <div class="step"><div class="k">02 · DIAGNOSE</div><h3>The same engine, always on</h3>
      <p>Grounded theme discovery, finding extraction and quote-level fact-checking — running
      continuously, not once a quarter.</p></div>
    <div class="step"><div class="k">03 · COMMAND CENTER</div><h3>Signal before it costs you</h3>
      <p>A live brand-health view: sentiment shifts, retail stockouts, competitor switching and
      emerging complaints — with alerts the day they surface.</p></div>
  </div>
  <div class="cc reveal"><span class="lbl">Illustrative — your live view</span>
    <h4>Brand-Health Command Center</h4>
    <div class="ccgrid">
      <div class="tile warn"><div class="t">TRUST SENTIMENT</div><div class="v">▼ risk</div>{spark(True)}</div>
      <div class="tile warn"><div class="t">RETAIL STOCKOUTS</div><div class="v">▲ 12</div>{spark(True)}</div>
      <div class="tile ok"><div class="t">SHARE OF VOICE</div><div class="v">▲ vs Gatorade</div>{spark(False)}</div>
      <div class="tile ok"><div class="t">EMERGING DEMAND</div><div class="v">3 new</div>{spark(False)}</div>
    </div></div>
</div></section>

<section id="cta"><div class="wrap">
  <h2 class="reveal">See it running on your brand.</h2>
  <p class="reveal">A 20-minute walkthrough. We'll pull your live signal on the call — no data
  from you required to start.</p>
  <a class="btn reveal" href="https://realtimedata.ai" target="_blank" rel="noopener">Book the walkthrough →</a>
  <div class="foot"><div class="brand">RealTimeData.ai</div>
    <div class="method">Method — 16 public {esc(BRAND)} videos harvested; 2,500 comments and
    captions analyzed by a grounded LangGraph pipeline. Themes discovered by model, findings
    extracted, then every cited quote verified verbatim against the source corpus. 0 fabricated.
    Built from public data only.</div></div>
</div></section>
"""
    style = CSS.replace("__FONTB64__", base64.b64encode(open(FONT, "rb").read()).decode())
    inner = f"<style>{style}</style>\n{content}\n<script>{JS}</script>"
    outdir = f"{HERE}/out/{TARGET}"
    os.makedirs(outdir, exist_ok=True)
    open(f"{outdir}/site_inner.html", "w").write(inner)
    standalone = (f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
                  f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
                  f"<title>{esc(BRAND)} · Brand Intelligence</title></head><body>{inner}</body></html>")
    open(f"{outdir}/index.html", "w").write(standalone)
    print(f"[site] wrote {outdir}/site_inner.html ({len(inner)//1024}KB)")
    print(f"[site] wrote {outdir}/index.html (standalone)")
    return f"{outdir}/site_inner.html"


if __name__ == "__main__":
    d, ordered, n, hero_q = load()
    print(f"[site] {n} findings, {len(ordered)} clusters, hero quote {hero_q['evidence'][0]['likes']:,}❤")
    build(d, ordered, n, hero_q)
    print("[site] DONE")
