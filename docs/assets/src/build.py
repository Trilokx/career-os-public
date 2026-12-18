#!/usr/bin/env python3
"""Career OS showcase assets: generates HTML mockups (fictional demo data) into src/html/
and renders them with headless Chrome into ../*.webp / ../social-preview.png.  Run: python3 build.py"""
import os, subprocess, math, shutil, tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.dirname(ROOT)
HTML = os.path.join(ROOT, "html")
os.makedirs(HTML, exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CWEBP = shutil.which("cwebp") or "/opt/homebrew/bin/cwebp"

IC = {
 "today": '<path d="M12 4v4M5.6 7.6l2.8 2.8M18.4 7.6l-2.8 2.8M3 16h18M6 20h12M8 16a4 4 0 0 1 8 0"/>',
 "board": '<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><path d="M8.5 8v7M12 8v4M15.5 8v9"/>',
 "compass": '<circle cx="12" cy="12" r="8.5"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
 "profile": '<rect x="3" y="5" width="18" height="14" rx="3"/><circle cx="9" cy="11" r="2"/><path d="M5.8 16c.6-1.5 1.8-2 3.2-2s2.6.5 3.2 2M14.5 10h3.5M14.5 14h3.5"/>',
 "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
 "moon": '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
 "spark": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM18 16l.8 2.2L21 19l-2.2.8L18 22l-.8-2.2L15 19l2.2-.8z"/>',
 "cal": '<rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
 "bell": '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5a2 2 0 0 0 4 0"/>',
 "arrow": '<path d="M5 12h14m-5-5 5 5-5 5"/>',
 "chev": '<path d="m9 6 6 6-6 6"/>', "chevl": '<path d="m15 6-6 6 6 6"/>', "chevd": '<path d="m6 9 6 6 6-6"/>',
 "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>', "x": '<path d="M6 6l12 12M18 6 6 18"/>',
 "mail": '<rect x="3" y="5.5" width="18" height="13" rx="2.5"/><path d="m4 8 8 5.5L20 8"/>',
 "undo": '<path d="M9 8 4.5 12.5 9 17M5 12.5h9a5 5 0 0 1 5 5"/>',
 "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
 "bookmark": '<path d="M7 4h10a1 1 0 0 1 1 1v15l-6-4-6 4V5a1 1 0 0 1 1-1z"/>',
 "more": '<circle cx="5" cy="12" r="1.5" fill="currentColor"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/><circle cx="19" cy="12" r="1.5" fill="currentColor"/>',
 "grid": '<rect x="4" y="4" width="7" height="7" rx="1.8"/><rect x="13" y="4" width="7" height="7" rx="1.8"/><rect x="4" y="13" width="7" height="7" rx="1.8"/><rect x="13" y="13" width="7" height="7" rx="1.8"/>',
 "list": '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
 "send": '<path d="M21 3 10 14M21 3l-7 18-4-7-7-4z"/>',
 "chat": '<path d="M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 3.5V17H6.5A2.5 2.5 0 0 1 4 14.5z"/>',
 "users": '<circle cx="9" cy="9" r="3.2"/><path d="M3.5 19c.6-3 2.8-4.5 5.5-4.5s4.9 1.5 5.5 4.5M16 6.2a3 3 0 0 1 0 5.6M18 14.8c1.5.6 2.4 2 2.7 4.2"/>',
 "bulb": '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z"/>',
 "brief": '<rect x="3" y="7" width="18" height="12" rx="2.5"/><path d="M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M3 12.5h18"/>',
 "cap": '<path d="m2.5 9.5 9.5-4.5 9.5 4.5-9.5 4.5zM6.5 11.5V16c0 1.2 2.5 2.5 5.5 2.5s5.5-1.3 5.5-2.5v-4.5"/>',
 "target": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1" fill="currentColor"/>',
 "pencil": '<path d="M4 20l1-4L16.5 4.5a2 2 0 0 1 3 3L8 19z"/>',
 "pin": '<path d="M12 21s-6.5-5.7-6.5-11a6.5 6.5 0 0 1 13 0c0 5.3-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.2"/>',
 "home": '<path d="M4 11 12 4l8 7v8.5a.5.5 0 0 1-.5.5H15v-6H9v6H4.5a.5.5 0 0 1-.5-.5z"/>',
 "gift": '<rect x="3.5" y="8" width="17" height="4" rx="1"/><path d="M5 12v8h14v-8M12 8v12M12 8C9 8 8 4.5 10 4.5S12 6.5 12 8zm0 0c3 0 4-3.5 2-3.5S12 6.5 12 8z"/>',
 "up": '<path d="M7 17 17 7M8 7h9v9"/>',
 "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
 "dollar": '<path d="M12 4v16M16 8c0-1.7-1.8-3-4-3s-4 1.3-4 3 1.8 2.6 4 3 4 1.3 4 3-1.8 3-4 3-4-1.3-4-3"/>',
}
def ic(n, s=18, sw=1.8, c=""):
    return f'<svg class="ic {c}" width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">{IC[n]}</svg>'

def mark(size=32, dark=False):
    bg, fg = ("#f4f4f6", "#17130e") if dark else ("#17130e", "#fff")
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="{bg}"/>'
            f'<path d="M19.4 11.5 A7 7 0 1 0 19.4 20.5" fill="none" stroke="{fg}" stroke-width="4" stroke-linecap="round"/><circle cx="23.4" cy="23.2" r="2.6" fill="#7c6cff"/></svg>')

CSS = """
@font-face{font-family:Geist;src:url('../fonts/geist-latin-wght-normal.woff2') format('woff2');font-weight:100 900}
*{box-sizing:border-box;margin:0;padding:0}
:root{--font:Geist,ui-sans-serif,system-ui,sans-serif;--canvas:#f1f1f6;--surface:#fff;--subtle:#e8e8f0;--line:#d9d9e4;--ink:#111118;--ink2:#464659;--ink3:#75758c;--acc:#4f46e5;--accs:#eef0ff;
--g1:rgb(99 102 241/.16);--g2:rgb(168 85 247/.10);--pos:#15803d;--poss:#ecfdf3;--cau:#b45309;--caus:#fff7ed;--neg:#b91c1c;
--shadow:0 0 0 1px rgb(18 18 40/.08),0 1px 2px rgb(18 18 40/.06),0 8px 24px -8px rgb(18 18 40/.14);--col:#e9e9f1;--track:#e7e7ef}
.dark{--canvas:#09090b;--surface:#131317;--subtle:#1c1c22;--line:#26262e;--ink:#f4f4f6;--ink2:#a3a3b2;--ink3:#6b6b7b;--acc:#8b8cff;--accs:#1d1d3c;
--g1:rgb(79 70 229/.30);--g2:rgb(147 51 234/.18);--pos:#4ade80;--poss:#10231a;--cau:#fbbf24;--caus:#2a1f0b;--neg:#f87171;
--shadow:0 0 0 1px rgb(255 255 255/.06);--col:#101014;--track:#222229}
html,body{width:100%;height:100%;overflow:hidden}
body{font-family:var(--font);color:var(--ink);-webkit-font-smoothing:antialiased;letter-spacing:-.005em;
background:radial-gradient(60rem 28rem at 15% -8%,var(--g1),transparent 70%),radial-gradient(40rem 24rem at 95% 0%,var(--g2),transparent 70%),var(--canvas)}
.app{display:grid;grid-template-columns:256px 1fr;width:1200px;height:750px;overflow:hidden}
.side{border-right:1px solid var(--line);padding:22px 14px 16px;display:flex;flex-direction:column;height:750px}
.dark .side{background:rgba(255,255,255,.01)}
.brand{display:flex;align-items:center;gap:11px;font-weight:620;font-size:17px;letter-spacing:-.02em;padding:0 8px;margin-bottom:34px}
.brand .tg{margin-left:auto;width:36px;height:36px;border-radius:50%;display:grid;place-items:center;background:var(--surface);box-shadow:var(--shadow);color:var(--ink2)}
.nav a{display:flex;align-items:center;gap:13px;height:45px;padding:0 14px;border-radius:15px;font-size:15px;font-weight:480;color:var(--ink2);margin-bottom:5px;position:relative}
.nav a.on{background:var(--surface);color:var(--ink);font-weight:580;box-shadow:var(--shadow)}
.dark .nav a.on{background:rgba(255,255,255,.07);box-shadow:none}
.nav a.on:before{content:"";position:absolute;left:-14px;top:12px;bottom:12px;width:4px;border-radius:0 4px 4px 0;background:var(--acc)}
.nav a .ic{color:var(--ink3)}.nav a.on .ic{color:var(--acc)}
.sp{flex:1}
.sys{background:var(--surface);box-shadow:var(--shadow);border-radius:20px;padding:15px 16px;font-size:12.5px;color:var(--ink3);line-height:1.5}
.dark .sys{background:rgba(255,255,255,.05);box-shadow:none}
.sys b{display:flex;align-items:center;gap:9px;color:var(--ink);font-size:14px;font-weight:580;margin-bottom:5px}
.dg{width:8px;height:8px;border-radius:50%;background:#22c55e}
.main{padding:36px 30px 0 38px;min-width:0;position:relative}
.eye{font-size:14px;color:var(--ink3)}
h1{font-size:34px;font-weight:620;letter-spacing:-.035em;line-height:1.15;margin-top:4px}
.card{background:var(--surface);border-radius:22px;box-shadow:var(--shadow)}
.dark .card{background:rgba(255,255,255,.04);box-shadow:0 0 0 1px rgba(255,255,255,.05)}
.row{display:flex;align-items:center}
.chip{display:inline-flex;align-items:center;gap:7px;border-radius:99px;padding:7px 14px;font-size:13.5px;font-weight:550;white-space:nowrap}
.pill{display:inline-flex;align-items:center;gap:6px;border-radius:99px;padding:4px 10px;font-size:12px;font-weight:600;white-space:nowrap}
.av{width:36px;height:36px;border-radius:11px;color:#fff;display:grid;place-items:center;font-weight:700;font-size:13.5px;flex:none;letter-spacing:.01em}
.h2{font-size:18px;font-weight:620;letter-spacing:-.02em}
.btn{display:inline-flex;align-items:center;gap:8px;height:42px;padding:0 20px;border-radius:99px;font-weight:600;font-size:14.5px;white-space:nowrap}
.btn.bl{background:#fff;color:#111118}.btn.d{background:var(--ink);color:var(--surface)}.btn.o{box-shadow:inset 0 0 0 1px var(--line);color:var(--ink)}
.btn.s{height:34px;padding:0 14px;font-size:13px}
svg text{font-family:var(--font)}
.hero{background:linear-gradient(135deg,#1b1640 0%,#3d32d4 55%,#7c3aed 100%);color:#fff;border-radius:26px;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;inset:0;background:radial-gradient(18rem 10rem at 100% 100%,rgba(255,255,255,.14),transparent 70%)}
"""
TH = {"dark": "dark", "light": ""}

def sidebar(active, dark):
    items = [("today", "Today"), ("board", "Board"), ("compass", "Insights"), ("profile", "Profile")]
    nav = "".join(f'<a class="{"on" if l==active else ""}">{ic(k,20)}<span>{l}</span></a>' for k, l in items)
    return (f'<aside class="side"><div class="brand">{mark(34,dark)}Career OS<div class="tg">{ic("sun" if dark else "moon",17)}</div></div><nav class="nav">{nav}</nav><div class="sp"></div>'
            f'<div class="sys"><b><span class="dg"></span>All systems running</b>Radar 3 hours ago · next at 08:00<div class="row" style="gap:7px;margin-top:9px;color:var(--ink3)">{ic("spark",15)}AI · screening on</div></div></aside>')

def page(title, eyebrow, active, body, dark, head_extra="", wide=None):
    cls = "dark" if dark else ""
    return (f'<!doctype html><html lang="en" class="{cls}"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head><body class="{cls}">'
            f'<div class="app">{sidebar(active,dark)}<main class="main"><div class="row" style="justify-content:space-between;align-items:flex-start"><div><div class="eye">{eyebrow}</div><h1>{title}</h1></div>{head_extra}</div>{body}</main></div></body></html>')

def ring(score, size=44, sw=4.5, dark=False):
    col = "#22c55e" if score >= 75 else ("#6366f1" if score >= 50 else "#f59e0b")
    r = (size - sw) / 2; c = 2 * math.pi * r
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" style="flex:none"><circle cx="{size/2}" cy="{size/2}" r="{r}" fill="none" stroke="var(--track)" stroke-width="{sw}"/>'
            f'<circle cx="{size/2}" cy="{size/2}" r="{r}" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" stroke-dasharray="{c*score/100:.1f} {c:.1f}" transform="rotate(-90 {size/2} {size/2})"/>'
            f'<text x="50%" y="50%" text-anchor="middle" dominant-baseline="central" font-size="{size*.3:.0f}" font-weight="650" fill="var(--ink)">{score}</text></svg>')

# ───────── demo data ─────────
EMP = {"NL": ("Northwind Logistics", "#7c3aed"), "HH": ("Harbor Health", "#0f766e"), "BM": ("Brightline Media", "#be123c"), "SS": ("Summit Software", "#c2410c"),
       "BE": ("Bluefield Energy", "#1d4ed8"), "PA": ("Pinecrest Analytics", "#4d7c0f"), "RR": ("Rivermark Retail", "#a21caf"), "LS": ("Lakeside Systems", "#be123c")}
def av(k, s=36):
    return f'<div class="av" style="background:{EMP[k][1]};width:{s}px;height:{s}px;border-radius:{s*.3:.0f}px;font-size:{s*.37:.0f}px">{k}</div>'
def tag(t, dark):
    cols = {"Operations": ("#e0e7ff", "#3730a3", "#25255a", "#a5b4fc"), "Public sector": ("#d1fae5", "#065f46", "#0f3326", "#6ee7b7"), "Tech": ("#ede9fe", "#5b21b6", "#2c1d57", "#c4b5fd")}
    a, b, ad, bd = cols[t]
    return f'<span class="pill" style="background:{ad if dark else a};color:{bd if dark else b}"><i style="width:6px;height:6px;border-radius:50%;background:currentColor"></i>{t}</span>'

# ───────── pages ─────────
def today(dark):
    chips = (f'<span class="chip" style="background:var(--accs);color:var(--acc)">{ic("spark",16)}5 new matches</span>'
             f'<span class="chip" style="background:var(--caus);color:var(--cau)">{ic("cal",16)}1 deadline this week</span>'
             f'<span class="chip" style="background:var(--surface);box-shadow:var(--shadow);color:var(--ink2)">{ic("bell",16)}2 follow-ups</span>')
    body = f"""
<div class="row" style="gap:10px;margin-top:14px">{chips}</div>
<div style="display:grid;grid-template-columns:1.45fr 1fr;gap:34px;margin-top:26px">
 <div>
  <div class="hero" style="padding:26px 28px;height:296px">
   <div class="row" style="gap:12px"><span class="pill" style="background:rgba(255,255,255,.2);padding:6px 13px;font-size:13px">Finish</span><span style="font-size:13.5px;opacity:.75">Prepare</span></div>
   <div class="row" style="gap:14px;margin-top:20px">{av('NL',42)}<span style="font-size:16px;opacity:.9">Northwind Logistics</span></div>
   <div style="font-size:26px;font-weight:640;letter-spacing:-.03em;margin-top:18px;max-width:420px;line-height:1.2">Operations Planner, Transport &amp; Warehousing</div>
   <div class="row" style="gap:8px;margin-top:16px">{''.join(f'<span class="pill" style="background:rgba(255,255,255,.18);font-size:13px;padding:6px 13px">{t}</span>' for t in ("5 days left","15 min commute","$62–78k"))}</div>
   <div style="margin-top:22px"><span class="btn bl">View {ic('arrow',17,2)}</span></div>
  </div>
  <div class="h2" style="margin:24px 0 12px">From your inbox</div>
  <div class="card" style="overflow:hidden">
   <div class="row" style="gap:14px;padding:18px 20px;align-items:flex-start">{av('SS',46)}<div><b style="font-weight:600;font-size:16px">Declined by Summit Software?</b><div style="font-size:13.5px;color:var(--ink3);margin-top:3px">Summit Software may be moving forward with other candidates · yesterday</div>
    <div class="row" style="gap:10px;margin-top:14px"><span class="btn d s">{ic('check',16,2.2)}Looks right</span><span class="btn o s">{ic('x',15,2)}Dismiss</span></div></div></div>
   <div class="row" style="gap:14px;padding:14px 20px;border-top:1px solid var(--line)">{av('LS',46)}<div style="flex:1"><b style="font-weight:600;font-size:16px">Lakeside Systems</b><div style="font-size:13.5px;color:var(--ink3);margin-top:3px">Automatic: Interview · 5 hours ago</div></div><span class="btn o s" style="color:var(--ink2)">{ic('undo',15)}Undo</span></div>
  </div>
 </div>
 <div>
  <div class="row" style="justify-content:space-between;margin-bottom:12px"><div class="h2">Progress</div><div class="row" style="gap:5px;color:var(--acc);font-size:14.5px;font-weight:600">Board {ic('chev',15,2.2)}</div></div>
  <div class="card" style="padding:18px 20px"><div class="row" style="justify-content:space-between">{''.join(f'<div><div style="font-size:30px;font-weight:650;letter-spacing:-.03em">{n}</div><div class="row" style="gap:6px;font-size:13px;color:var(--ink2);margin-top:3px"><i style="width:7px;height:7px;border-radius:50%;background:{c}"></i>{l}</div></div>' for n,l,c in (("1","Ready","#22c55e"),("1","Preparing","#818cf8"),("3","Active","#8b5cf6"),("8","Declined","#8b8ba0")))}</div>
   <div class="row" style="gap:3px;margin-top:16px;height:6px"><i style="flex:1;background:#22c55e;border-radius:9px;height:6px"></i><i style="flex:1;background:#818cf8;border-radius:9px;height:6px"></i><i style="flex:3;background:#8b5cf6;border-radius:9px;height:6px"></i><i style="flex:8;background:var(--ink3);opacity:.5;border-radius:9px;height:6px"></i></div></div>
  <div class="h2" style="margin:28px 0 12px">Follow up</div>
  <div class="card" style="overflow:hidden">
   <div class="row" style="gap:14px;padding:16px 18px">{av('SS',44)}<div style="flex:1"><b style="font-weight:600;font-size:15.5px">Implementation Specialist</b><div style="font-size:13px;color:var(--ink3);margin-top:3px">Summit Software · Austin · hybrid</div></div><span class="pill" style="background:var(--caus);color:var(--cau);font-size:13px;padding:6px 11px">13 d</span></div>
   <div class="row" style="gap:14px;padding:16px 18px;border-top:1px solid var(--line)">{av('HH',44)}<div style="flex:1"><b style="font-weight:600;font-size:15.5px">Process Coordinator</b><div style="font-size:13px;color:var(--ink3);margin-top:3px">Harbor Health · Portland</div></div><span class="pill" style="background:var(--caus);color:var(--cau);font-size:13px;padding:6px 11px">12 d</span></div>
  </div>
  <div class="row" style="gap:8px;justify-content:center;margin-top:22px;font-size:13px;color:var(--ink3)"><i class="dg"></i>All running · radar 3 hours ago</div>
 </div>
</div>"""
    return page("Good evening", "Thursday, December 17", "Today", body, dark)

COLS = [("New", "#818cf8", "Highest score first, save or skip", [("HH", "Process Improvement Lead", "Harbor Health", 80, "Operations", "12 d left", "24 min"), ("RR", "Supply Chain Analyst", "Rivermark Retail", 80, "Operations", "9 d left", "31 min"), ("SS", "Implementation Consultant", "Summit Software", 60, "Tech", None, "18 min")]),
        ("Saved", "#38bdf8", "", [("BM", "Business Analyst", "Brightline Media", 80, "Operations", "7 d left", "27 min")]),
        ("Preparing", "#f59e0b", "", [("NL", "Operations Planner", "Northwind Logistics", 100, "Operations", "5 d left", None)]),
        ("Ready", "#22c55e", "", [("PA", "Data Analyst", "Pinecrest Analytics", 80, "Tech", "3 d left", None)])]
def board(dark):
    stages = [("New", 5, "#818cf8"), ("Saved", 1, "#38bdf8"), ("Preparing", 1, "#f59e0b"), ("Ready", 1, "#22c55e"), ("Sent", 2, "#a855f7"), ("Interview", 1, "#ec4899"), ("Declined", 8, "#ef4444")]
    tabs = "".join(f'<span class="chip" style="background:var(--surface);box-shadow:var(--shadow);padding:8px 14px;font-size:13.5px"><i style="width:7px;height:7px;border-radius:50%;background:{c}"></i>{n}<span style="color:var(--ink3);font-weight:450">{k}</span></span>' for n, k, c in stages[:5])
    cols = ""
    for name, c, hint, cards in COLS:
        cs = ""
        for k, role, emp, sc, tg, dl, mins in cards:
            meta = "".join(x for x in (tag(tg, dark), f'<span class="row" style="gap:5px;font-size:12.5px;color:{"var(--cau)" if dl else "var(--ink3)"}">{ic("cal",14)}{dl}</span>' if dl else "", f'<span class="row" style="gap:5px;font-size:12.5px;color:var(--ink3)">{ic("clock",14)}{mins}</span>' if mins else ""))
            if name == "New":
                act = f'<div class="row" style="gap:8px;margin-top:14px"><span class="btn o s" style="height:36px">{ic("x",14,2)}Skip</span><span class="btn s" style="height:36px;background:var(--accs);color:var(--acc)">{ic("bookmark",15)}Save</span></div>'
            else:
                lab = {"Saved": "Prepare", "Preparing": "Ready", "Ready": "Send"}[name]
                act = f'<div class="row" style="gap:8px;margin-top:14px"><span class="btn d s" style="height:36px">{lab} {ic("arrow",14,2.2)}</span></div>'
            cs += (f'<div class="card" style="padding:16px;margin-bottom:12px;background:var(--surface)"><div class="row" style="gap:12px;align-items:flex-start">{av(k,40)}<div style="flex:1"><b style="font-size:15px;font-weight:620;line-height:1.25;display:block;letter-spacing:-.01em">{role}</b>'
                   f'<div style="font-size:13px;color:var(--ink3);margin-top:3px">{emp}</div></div>{ring(sc,40,4)}</div><div class="row" style="gap:10px;margin-top:12px;flex-wrap:wrap">{meta}</div>{act}</div>')
        cols += (f'<div style="background:var(--col);border-radius:22px;padding:14px 12px 4px;width:276px;flex:none;height:560px;overflow:hidden"><div class="row" style="justify-content:space-between;padding:2px 6px 4px"><div class="row" style="gap:9px;font-weight:620;font-size:15px"><i style="width:9px;height:9px;border-radius:50%;background:{c}"></i>{name}</div>'
                 f'<span class="pill" style="background:var(--surface);box-shadow:var(--shadow)">{len(cards)}</span></div><div style="font-size:12px;color:var(--ink3);padding:0 6px 10px;min-height:20px">{hint}</div>{cs}</div>')
    ext = f'<div class="row" style="gap:8px"><span class="btn d" style="width:56px;padding:0;justify-content:center">{ic("grid",19)}</span><span class="btn" style="width:56px;padding:0;justify-content:center;background:var(--surface);box-shadow:var(--shadow)">{ic("list",19)}</span></div>'
    body = f'<div class="row" style="gap:9px;margin-top:20px">{tabs}</div><div class="row" style="gap:14px;margin-top:16px;margin-right:-30px">{cols}</div>'
    return page("Board", "From incoming to done", "Board", body, dark, ext)

def vacancy(dark):
    def tile(icn, v, l): return f'<div class="card" style="padding:14px 16px;height:96px">{ic(icn,19)}<div style="font-size:17px;font-weight:620;margin-top:9px;letter-spacing:-.02em">{v}</div><div style="font-size:12.5px;color:var(--ink3);margin-top:2px">{l}</div></div>'
    chk = lambda col, ico, t, s: f'<div class="row" style="gap:12px;align-items:flex-start;margin-top:14px"><span style="color:{col};margin-top:2px">{ic(ico,19,2)}</span><div><div style="font-size:15px;font-weight:560">{t}</div><div style="font-size:13px;color:var(--ink3);margin-top:3px;line-height:1.4">{s}</div></div></div>'
    body = f"""
<div style="position:absolute;top:22px;left:38px;right:30px" class="row"><div class="card" style="width:44px;height:44px;border-radius:50%;display:grid;place-items:center">{ic('chevl',19)}</div><div class="sp"></div><div class="card" style="width:44px;height:44px;border-radius:50%;display:grid;place-items:center">{ic('up',18)}</div></div>
<div style="display:grid;grid-template-columns:1.2fr 1fr;gap:34px;margin-top:70px">
 <div>
  <div class="row" style="gap:14px">{av('NL',58)}<div style="flex:1"><b style="font-size:17px;font-weight:600">Northwind Logistics</b><div style="font-size:14px;color:var(--ink3);margin-top:3px">Riverton</div></div><div style="width:58px;height:58px;border-radius:50%;box-shadow:0 0 0 4px #22c55e inset;display:grid;place-items:center;font-weight:650;font-size:16px">100</div></div>
  <div style="font-size:34px;font-weight:640;letter-spacing:-.035em;line-height:1.1;margin-top:20px">Operations Planner,<br>Transport &amp; Warehousing</div>
  <div class="row" style="gap:8px;margin-top:16px"><span class="pill" style="background:var(--poss);color:var(--pos);padding:7px 13px;font-size:13px">{ic('check',14,2.4)}Open · checked 2 hours ago</span><span class="pill" style="background:var(--accs);color:var(--acc);padding:7px 13px;font-size:13px">Preparing</span><span class="pill" style="background:var(--poss);color:var(--pos);padding:7px 13px;font-size:13px">Apply</span></div>
  <div class="h2" style="margin:26px 0 12px">At a glance</div>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
   <div class="card" style="padding:18px;height:268px"><div class="row" style="gap:9px;color:var(--ink2);font-weight:600;font-size:14px"><span style="color:var(--acc)">{ic('target',18)}</span>What you will do</div>
    <ul style="margin:14px 0 0 4px;padding-left:16px;font-size:14.5px;line-height:1.45;color:var(--ink);display:grid;gap:9px"><li>Plan transport and warehouse capacity</li><li>Turn floor bottlenecks into process improvements</li><li>Track KPIs and write work instructions</li></ul></div>
   <div class="card" style="padding:18px;height:268px"><div class="row" style="gap:9px;color:var(--ink2);font-weight:600;font-size:14px"><span style="color:var(--acc)">{ic('gift',18)}</span>What they offer</div>
    <ul style="margin:14px 0 0 4px;padding-left:16px;font-size:14.5px;line-height:1.45;color:var(--ink);display:grid;gap:9px"><li>Up to $78k per year</li><li>36 hours, 2 days remote</li><li>Permanent contract after one year</li></ul></div>
  </div>
 </div>
 <div>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">{tile('clock','15 min','Commute')}{tile('home','Hybrid','Work style')}{tile('dollar','$62–78k','Salary per year')}{tile('cal','Dec 22 · 5 d','Closes')}</div>
  <div class="btn bl" style="width:100%;justify-content:center;height:56px;margin-top:18px;font-size:16px;box-shadow:0 0 0 1px rgba(0,0,0,.06)">Ready to send</div>
  <div class="h2" style="margin:24px 0 12px">Fit</div>
  <div class="card" style="padding:18px 20px;height:330px">
   <div class="row" style="gap:10px"><span class="pill" style="background:var(--poss);color:var(--pos);font-size:13px;padding:6px 12px">Apply · 5/5</span><span style="font-size:12.5px;color:var(--ink3)">1 met · 1 partly · 1 unclear</span></div>
   <div style="font-size:15.5px;line-height:1.5;margin-top:14px">Strong match on planning and process improvement in logistics; show specific experience with the warehouse system.</div>
   {chk('var(--pos)','check','Bachelor-level analytical skills','Bachelor’s in Logistics, 9 years of experience')}
   {chk('var(--cau)','clock','Planning and inventory experience','Schedules and stock accuracy at a regional distribution center')}
   {chk('var(--ink3)','info','Warehouse system knowledge','Check first')}
  </div>
 </div>
</div>"""
    return page("", "", "Board", body, dark).replace('<h1></h1>', '').replace('<div class="eye"></div>', '')

def insights(dark):
    def kpi(col, icn, v, t, s): return f'<div class="card" style="padding:18px 20px;height:176px"><div style="width:40px;height:40px;border-radius:50%;background:{col};color:#fff;display:grid;place-items:center">{ic(icn,19)}</div><div style="font-size:34px;font-weight:650;letter-spacing:-.04em;margin-top:14px">{v}</div><div style="font-size:14px;font-weight:560;margin-top:2px">{t}</div><div style="font-size:12.5px;color:var(--ink3);margin-top:2px">{s}</div></div>'
    ringw = (f'<svg width="96" height="96" viewBox="0 0 96 96" style="flex:none"><circle cx="48" cy="48" r="40" fill="none" stroke="rgba(255,255,255,.14)" stroke-width="8"/><circle cx="48" cy="48" r="40" fill="none" stroke="#a5b4fc" stroke-width="8" stroke-linecap="round" stroke-dasharray="50 251" transform="rotate(-90 48 48)"/>'
             f'<text x="48" y="48" text-anchor="middle" font-size="26" font-weight="650" fill="#fff">1</text><text x="48" y="66" text-anchor="middle" font-size="12" fill="rgba(255,255,255,.65)">of 5</text></svg>')
    bar = lambda lab, v, w, col, sub: (f'<div style="display:grid;grid-template-columns:96px 1fr;align-items:center;margin-top:12px"><span style="font-size:14px;color:var(--ink2)">{lab}</span>'
        f'<div><div style="height:30px;border-radius:9px;background:var(--track);overflow:hidden"><div style="width:{w}%;height:100%;background:{col};border-radius:9px;color:#fff;font-weight:650;font-size:14px;padding:6px 10px">{v}</div></div>' + (f'<div style="font-size:12px;color:var(--ink3);margin:6px 0 0 0">↓ {sub}</div>' if sub else '') + '</div></div>')
    obs = "".join(f'<div class="row" style="gap:14px;padding:15px 18px;{"border-top:1px solid var(--line)" if i else ""}"><span style="width:34px;height:34px;border-radius:50%;background:var(--accs);color:var(--acc);display:grid;place-items:center;flex:none">{ic("bulb",17)}</span><span style="font-size:14.5px;line-height:1.4">{t}</span></div>' for i, t in enumerate(
        ["Operations roles bring the most replies: 67% of your applications.", "AI sees the best match in Operations (average 3.8/5).", "Employers in the logistics sector deliver the most matches you save.", "2 applications are waiting for a reply; responses usually arrive within 5 days."]))
    body = f"""
<div style="display:grid;grid-template-columns:1.02fr 1fr 1fr;gap:16px;margin-top:22px">
 <div class="hero" style="grid-row:span 2;padding:22px;height:376px"><div style="font-size:12.5px;letter-spacing:.1em;font-weight:600;opacity:.65">THIS WEEK</div><div class="row" style="gap:16px;margin-top:16px">{ringw}<div><div style="font-size:18px;font-weight:620;line-height:1.25">4 more applications to reach your weekly goal</div><div style="font-size:13px;opacity:.65;margin-top:8px;line-height:1.4">Tap the ring to change your goal.</div></div></div><div class="row" style="gap:8px;margin-top:70px;justify-content:space-between">{"".join(f'<div style="text-align:center;font-size:11.5px;opacity:.7"><div style="width:30px;height:30px;border-radius:50%;margin-bottom:6px;{"background:#a5b4fc" if i==3 else "background:rgba(255,255,255,.14)"}"></div>{d}</div>' for i,d in enumerate(("Mon","Tue","Wed","Thu","Fri","Sat","Sun")))}</div></div>
 {kpi('#6366f1','send','19','Sent','2 awaiting a reply')}{kpi('#16a34a','chat','47%','Response rate','9 of 19')}
 {kpi('#ec4899','users','1','Interviews','no offers yet')}{kpi('#f59e0b','clock','15 d','Response time','median after sending')}
</div>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:34px;margin-top:26px">
 <div><div class="h2" style="margin-bottom:12px">Funnel</div><div class="card" style="padding:12px 20px 18px">{bar('Sent','19',100,'#6366f1','47% moved on')}{bar('Response','9',47,'#16a34a','11% moved on')}{bar('Interview','1',8,'#ec4899','0% moved on')}</div></div>
 <div><div class="h2" style="margin-bottom:12px">What stands out</div><div class="card" style="overflow:hidden">{obs}</div></div>
</div>"""
    return page("Insights", "Is your approach working?", "Insights", body, dark)

def profile(dark):
    tabs = "".join(f'<span class="chip" style="{"background:var(--ink);color:var(--surface)" if i==0 else "color:var(--ink2)"};padding:10px 18px;font-size:14.5px">{t}</span>' for i, t in enumerate(("Profile", "Search profile", "Documents", "Growth", "System")))
    def cv(code, title, d): return f'<div class="row" style="gap:16px;padding:16px 18px;border-top:1px solid var(--line)"><div style="width:52px;height:48px;border-radius:14px;background:var(--accs);color:var(--acc);display:grid;place-items:center;font-weight:700;font-size:12px;letter-spacing:.04em">{code}</div><div style="flex:1"><b style="font-size:16px;font-weight:600">{title}</b><div style="font-size:13px;color:var(--ink3);margin-top:3px">{d}</div></div><span style="color:var(--ink3)">{ic("up",17)}</span></div>'
    body = f"""
<div class="row" style="gap:6px;margin-top:20px;background:var(--col);border-radius:99px;padding:5px;width:max-content">{tabs}</div>
<div class="hero" style="margin-top:22px;padding:28px 30px 24px;height:314px;background:linear-gradient(135deg,#0d0c10 0%,#1d1747 55%,#3b1f7a 100%)">
 <div style="font-size:14px;opacity:.7">Alex Morgan</div>
 <div style="font-size:25px;font-weight:620;letter-spacing:-.03em;line-height:1.3;margin-top:8px;max-width:820px">Operations planner who keeps schedules, inventory and processes in order, and builds their own tools.</div>
 <div style="display:grid;grid-template-columns:1fr 1fr 1.3fr;gap:20px;margin-top:22px">
  {''.join(f'<div class="row" style="gap:14px;align-items:flex-start"><span style="width:44px;height:44px;border-radius:50%;background:rgba(255,255,255,.1);display:grid;place-items:center;flex:none">{ic(i,20)}</span><div><div style="font-size:12.5px;opacity:.6">{a}</div><div style="font-size:14.5px;margin-top:2px;line-height:1.35">{b}</div></div></div>' for i,a,b in (("brief","Now","Planning Team Lead · Regional Distribution Center"),("cap","Education","Bachelor’s · Logistics"),("target","Next step","Process coordinator or planner in logistics, day shift, partly remote")))}
 </div>
 <div class="row" style="justify-content:space-between;margin-top:20px;font-size:13px;opacity:.75"><span>Direction mix</span><span>Adjust ↗</span></div>
 <div class="row" style="gap:3px;margin-top:9px;height:8px"><i style="flex:25;background:#0f9f8a;height:8px;border-radius:9px"></i><i style="flex:35;background:#4f46e5;height:8px;border-radius:9px"></i><i style="flex:40;background:#8b3cf0;height:8px;border-radius:9px"></i></div>
 <div class="row" style="gap:18px;margin-top:10px;font-size:13px">{''.join(f'<span class="row" style="gap:7px"><i style="width:8px;height:8px;border-radius:50%;background:{c}"></i>{n} <span style="opacity:.6">{p}</span></span>' for n,p,c in (("Public sector","25%","#0f9f8a"),("Operations","35%","#4f46e5"),("Tech","40%","#8b3cf0")))}</div>
</div>
<div style="display:grid;grid-template-columns:1.1fr 1fr;gap:34px;margin-top:24px">
 <div><div class="row" style="justify-content:space-between;margin-bottom:12px"><div class="h2">Resumes</div><span style="font-size:13.5px;color:var(--ink3)">2 versions</span></div><div class="card" style="overflow:hidden;margin-top:0"><div style="height:0"></div>{cv('FULL','Resume · October 2026','Dec 17').replace('border-top:1px solid var(--line)','')}{cv('ONE','Resume, one page · October 2026','Dec 17')}</div></div>
 <div><div class="h2" style="margin-bottom:12px">Your writing style</div><div class="card" style="padding:18px 20px"><div class="row" style="gap:16px;align-items:flex-start"><span style="width:50px;height:50px;border-radius:50%;background:var(--accs);color:var(--acc);display:grid;place-items:center;flex:none">{ic('pencil',21)}</span><div><b style="font-size:16.5px;font-weight:620">Add a writing sample</b><div style="font-size:13.5px;color:var(--ink3);margin-top:5px;line-height:1.45">A text you wrote yourself (email, letter). Letters adopt the tone and sentence length, not the content.</div></div></div></div></div>
</div>"""
    return page("Profile", "Who you are and what you look for", "Profile", body, dark)

# ───────── phones ─────────
PCSS = """
.ph{width:390px;height:844px;position:relative;overflow:hidden;background:radial-gradient(40rem 20rem at 15% -8%,var(--g1),transparent 70%),var(--canvas);color:var(--ink);font-family:var(--font)}
.ph .in{padding:34px 22px 100px}
.pnav{position:absolute;left:14px;right:14px;bottom:14px;height:62px;border-radius:99px;background:var(--surface);box-shadow:var(--shadow);display:flex;align-items:center;justify-content:space-around;font-size:11px;color:var(--ink3)}
.dark .pnav{background:#1a1a20}
.pnav div{display:flex;flex-direction:column;align-items:center;gap:3px;padding:7px 12px;border-radius:99px}
.pnav div.on{background:var(--ink);color:var(--surface);font-weight:650}
"""
def pnav(active):
    t = [("today", "Today"), ("board", "Board"), ("compass", "Insights"), ("profile", "Profile")]
    return '<div class="pnav">' + "".join(f'<div class="{"on" if l==active else ""}">{ic(k,20)}{l}</div>' for k, l in t) + '</div>'
def ph_today(dark):
    return (f'<div class="ph"><div class="in"><div class="row" style="gap:10px">{mark(30,dark)}<b style="font-size:16px">Career OS</b><span class="pill" style="margin-left:auto;background:var(--surface);box-shadow:var(--shadow);padding:6px 12px"><i class="dg"></i>Live</span></div>'
            f'<div class="eye" style="margin-top:28px;font-size:13px">Thursday, December 17</div><div style="font-size:34px;font-weight:640;letter-spacing:-.035em;margin-top:2px">Good evening</div>'
            f'<div class="row" style="gap:8px;flex-wrap:wrap;margin-top:14px"><span class="chip" style="background:var(--accs);color:var(--acc);font-size:12px;padding:6px 11px">5 new matches</span><span class="chip" style="background:var(--caus);color:var(--cau);font-size:12px;padding:6px 11px">1 deadline this week</span><span class="chip" style="background:var(--surface);box-shadow:var(--shadow);font-size:12px;padding:6px 11px;color:var(--ink2)">2 follow-ups</span></div>'
            f'<div class="hero" style="margin-top:22px;padding:20px;height:250px"><div class="row" style="gap:10px"><span class="pill" style="background:rgba(255,255,255,.2)">Finish</span><span style="font-size:12px;opacity:.7">Prepare</span></div><div class="row" style="gap:10px;margin-top:16px">{av("NL",34)}<span style="font-size:14px">Northwind Logistics</span></div>'
            f'<div style="font-size:22px;font-weight:640;letter-spacing:-.025em;margin-top:14px;line-height:1.2">Operations Planner, Transport &amp; Warehousing</div><div class="row" style="gap:7px;margin-top:12px"><span class="pill" style="background:rgba(255,255,255,.18)">5 days left</span><span class="pill" style="background:rgba(255,255,255,.18)">15 min</span><span class="pill" style="background:rgba(255,255,255,.18)">$62–78k</span></div><div style="margin-top:16px"><span class="btn bl s" style="height:38px">View {ic("arrow",15,2)}</span></div></div>'
            f'<div class="row" style="justify-content:space-between;margin-top:24px"><b style="font-size:17px">From your inbox</b><span style="font-size:12.5px;color:var(--ink3)">Gmail</span></div>'
            f'<div class="card" style="padding:14px;margin-top:12px"><div class="row" style="gap:12px;align-items:flex-start">{av("SS",38)}<div><b style="font-size:14.5px">Declined by Summit Software?</b><div style="font-size:12px;color:var(--ink3);margin-top:3px">May be moving forward with other candidates · yesterday</div></div></div></div></div>{pnav("Today")}</div>')
def ph_insights(dark):
    def k(col, icn, v, t, s): return f'<div class="card" style="padding:14px"><div style="width:34px;height:34px;border-radius:50%;background:{col};color:#fff;display:grid;place-items:center">{ic(icn,16)}</div><div style="font-size:28px;font-weight:650;letter-spacing:-.03em;margin-top:10px">{v}</div><div style="font-size:13px;font-weight:560">{t}</div><div style="font-size:11.5px;color:var(--ink3);margin-top:1px">{s}</div></div>'
    return (f'<div class="ph"><div class="in"><div class="eye" style="font-size:13px">Is your approach working?</div><div style="font-size:34px;font-weight:640;letter-spacing:-.035em">Insights</div>'
            f'<div class="hero" style="margin-top:18px;padding:18px;height:140px"><div style="font-size:11px;letter-spacing:.1em;opacity:.65;font-weight:600">THIS WEEK</div><div class="row" style="gap:14px;margin-top:10px"><div style="width:62px;height:62px;border-radius:50%;border:7px solid rgba(255,255,255,.14);border-top-color:#a5b4fc;display:grid;place-items:center;font-weight:650;font-size:18px">1</div><div style="font-size:15px;font-weight:620;line-height:1.25">4 more applications to reach your weekly goal</div></div></div>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px">{k("#6366f1","send","19","Sent","2 awaiting a reply")}{k("#16a34a","chat","47%","Response","9 of 19")}{k("#ec4899","users","1","Interviews","no offers yet")}{k("#f59e0b","clock","15 d","Response time","median")}</div>'
            f'<b style="font-size:17px;display:block;margin-top:22px">Funnel</b><div class="card" style="padding:12px 14px;margin-top:10px"><div class="row" style="gap:12px;font-size:13px;color:var(--ink2)"><span style="width:60px">Sent</span><div style="flex:1;height:26px;border-radius:8px;background:#6366f1;color:#fff;font-weight:650;font-size:13px;padding:5px 9px">19</div></div><div class="row" style="gap:12px;font-size:13px;color:var(--ink2);margin-top:10px"><span style="width:60px">Response</span><div style="flex:1;height:26px;border-radius:8px;background:var(--track)"><div style="width:47%;height:100%;border-radius:8px;background:#16a34a;color:#fff;font-weight:650;font-size:13px;padding:5px 9px">9</div></div></div></div></div>{pnav("Insights")}</div>')
def ph_vac(dark):
    t = lambda i, v, l: f'<div class="card" style="padding:12px 14px">{ic(i,17)}<div style="font-size:15px;font-weight:620;margin-top:7px">{v}</div><div style="font-size:11.5px;color:var(--ink3)">{l}</div></div>'
    return (f'<div class="ph"><div class="in" style="padding-top:26px"><div class="row" style="justify-content:space-between"><div class="card" style="width:38px;height:38px;border-radius:50%;display:grid;place-items:center">{ic("chevl",17)}</div><div class="card" style="width:38px;height:38px;border-radius:50%;display:grid;place-items:center">{ic("up",16)}</div></div>'
            f'<div class="row" style="gap:12px;margin-top:20px">{av("NL",46)}<div style="flex:1"><b style="font-size:15px">Northwind Logistics</b><div style="font-size:12.5px;color:var(--ink3)">Riverton</div></div><div style="width:46px;height:46px;border-radius:50%;box-shadow:0 0 0 3px #22c55e inset;display:grid;place-items:center;font-weight:650;font-size:13px">100</div></div>'
            f'<div style="font-size:27px;font-weight:640;letter-spacing:-.03em;line-height:1.12;margin-top:16px">Operations Planner, Transport &amp; Warehousing</div>'
            f'<div class="row" style="gap:6px;margin-top:12px;flex-wrap:wrap"><span class="pill" style="background:var(--poss);color:var(--pos)">{ic("check",12,2.6)}Open · checked 2 hours ago</span><span class="pill" style="background:var(--accs);color:var(--acc)">Preparing</span></div>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:18px">{t("clock","15 min","Commute")}{t("home","Hybrid","Work style")}{t("dollar","$62–78k","Per year")}{t("cal","Dec 22 · 5 d","Closes")}</div>'
            f'<b style="font-size:17px;display:block;margin-top:20px">At a glance</b><div class="card" style="padding:14px;margin-top:10px"><div class="row" style="gap:8px;font-size:13px;font-weight:600;color:var(--ink2)"><span style="color:var(--acc)">{ic("target",16)}</span>What you will do</div><ul style="margin:10px 0 0 4px;padding-left:15px;font-size:13.5px;line-height:1.4;display:grid;gap:6px"><li>Plan transport and warehouse capacity</li><li>Turn floor bottlenecks into improvements</li></ul></div>'
            f'<div class="btn bl" style="position:absolute;left:22px;right:22px;bottom:92px;justify-content:center;height:50px;box-shadow:0 8px 24px rgba(0,0,0,.25)">Ready to send</div></div>{pnav("Board")}</div>')

def phones(dark):
    cls = "dark" if dark else ""
    def frame(inner, x, y, rot=0):
        return (f'<div style="position:absolute;left:{x}px;top:{y}px;width:312px;height:675px;border-radius:50px;padding:7px;background:{"#1a1a24" if dark else "#fff"};box-shadow:0 0 0 1.5px {"rgba(255,255,255,.12)" if dark else "rgba(17,17,24,.14)"},0 40px 80px -20px rgba({"0,0,0,.7" if dark else "49,46,129,.35"});transform:rotate({rot}deg)">'
                f'<div style="width:298px;height:661px;border-radius:44px;overflow:hidden;position:relative"><div style="transform:scale(.764);transform-origin:0 0;width:390px;height:844px">{inner}</div></div></div>')
    return (f'<!doctype html><html class="{cls}"><head><meta charset="utf-8"><style>{CSS}{PCSS}html,body{{width:1200px;height:750px}}</style></head><body class="{cls}"><div style="position:relative;width:1200px;height:750px">'
            f'{frame(ph_today(dark),132,64)}{frame(ph_insights(dark),444,30)}{frame(ph_vac(dark),756,64)}</div></body></html>')

# ───────── banners & social ─────────
def banner(dark):
    cls = "dark" if dark else ""
    ink = "#f4f4f6" if dark else "#111118"; sub = "#a3a3b2" if dark else "#464659"
    return f"""<!doctype html><html class="{cls}"><head><meta charset="utf-8"><style>{CSS}{PCSS}
html,body{{width:1200px;height:600px}}
body{{position:relative;overflow:hidden}}
.gridl{{position:absolute;inset:0;background-image:linear-gradient(rgba({"255,255,255" if dark else "17,17,24"},.04) 1px,transparent 1px),linear-gradient(90deg,rgba({"255,255,255" if dark else "17,17,24"},.04) 1px,transparent 1px);background-size:44px 44px}}
.l{{position:absolute;left:58px;top:52px;width:560px;z-index:3}}
.l h2{{font-size:62px;line-height:1.02;letter-spacing:-.045em;font-weight:660;margin-top:40px}}
.grad{{background:linear-gradient(90deg,#8b8cff,#38bdf8);-webkit-background-clip:text;color:transparent}}
.l p{{font-size:18.5px;line-height:1.5;color:{sub};margin-top:20px;max-width:520px}}
.pls{{display:flex;flex-wrap:wrap;gap:10px;margin-top:24px;width:480px}}.pls span{{display:flex;align-items:center;gap:9px;border-radius:99px;padding:10px 18px;font-size:15.5px;font-weight:580;background:var(--surface);box-shadow:var(--shadow)}}
.pls i{{width:9px;height:9px;border-radius:50%}}
.shot{{position:absolute;left:640px;top:70px;width:1000px;height:625px;border-radius:24px;overflow:hidden;box-shadow:0 0 0 1px var(--line),0 30px 80px -10px rgba({"0,0,0,.7" if dark else "49,46,129,.35"});transform:perspective(1800px) rotateY(-11deg) rotateX(4deg) rotateZ(1deg)}}
.shot img{{width:100%;display:block}}
.pho{{position:absolute;left:910px;top:292px;width:226px;height:520px;border-radius:38px;overflow:hidden;box-shadow:0 0 0 5px {"#1a1a24" if dark else "#fff"},0 0 0 6px var(--line),0 30px 60px -10px rgba(0,0,0,.45);z-index:2}}
.pho>div{{transform:scale(.58);transform-origin:0 0;width:390px;height:844px}}
</style></head><body class="{cls}"><div class="gridl"></div>
<div class="l"><div class="row" style="gap:14px">{mark(58,dark)}<span style="font-size:32px;font-weight:620;letter-spacing:-.03em">Career OS</span></div>
<h2>Your job search,<br><span class="grad">on autopilot.</span></h2>
<p>Finds the right vacancies every morning, explains the fit, drafts the letter in your voice and keeps every application up to date from your inbox.</p>
<div class="pls"><span><i style="background:#22c55e"></i>Daily radar</span><span><i style="background:#8b8cff"></i>AI fit reports</span><span><i style="background:#f59e0b"></i>Letters in your voice</span><span><i style="background:#38bdf8"></i>Inbox-synced board</span></div></div>
<div class="shot"><img src="../../_tmp/board-{"dark" if dark else "light"}.png"></div>
<div class="pho">{ph_today(dark)}</div></body></html>"""

def social():
    return f"""<!doctype html><html class="dark"><head><meta charset="utf-8"><style>{CSS}{PCSS}
html,body{{width:1280px;height:640px}}body{{position:relative;overflow:hidden}}
.l{{position:absolute;left:72px;top:76px;width:560px}}
.l h2{{font-size:66px;line-height:1.02;letter-spacing:-.045em;font-weight:660;margin-top:56px}}
.grad{{background:linear-gradient(90deg,#8b8cff,#38bdf8);-webkit-background-clip:text;color:transparent}}
.l p{{font-size:22px;line-height:1.45;color:#a3a3b2;margin-top:24px}}
.s{{position:absolute;left:680px;top:78px;width:900px;height:562px;border-radius:22px;overflow:hidden;box-shadow:0 0 0 1px rgba(255,255,255,.1),0 30px 80px rgba(0,0,0,.6)}}
.s img{{width:100%;display:block}}
.foot{{position:absolute;left:72px;bottom:48px;font-size:15px;color:#6b6b7b;font-weight:550}}
</style></head><body><div class="l"><div class="row" style="gap:16px">{mark(64,True)}<span style="font-size:36px;font-weight:620;letter-spacing:-.03em">Career OS</span></div>
<h2>Your job search,<br><span class="grad">on autopilot.</span></h2><p>The career operating system that does the busywork.</p></div>
<div class="s"><img src="../../_tmp/today-dark.png"></div><div class="foot">Illustrative mockup · fictional demo data</div></body></html>"""

# ───────── render ─────────
def write(name, c):
    open(os.path.join(HTML, name + ".html"), "w").write(c)

def shot(name, w, h, scale, out):
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--force-device-scale-factor={scale}", f"--window-size={w},{h}",
                    "--virtual-time-budget=4000", "--allow-file-access-from-files", f"--screenshot={out}", "file://" + os.path.join(HTML, name + ".html")],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def webp(png, out, q=88):
    subprocess.run([CWEBP, "-quiet", "-q", str(q), "-m", "6", "-sharp_yuv", png, "-o", out], check=True)

if __name__ == "__main__":
    tmp = os.path.join(OUTDIR, "_tmp"); os.makedirs(tmp, exist_ok=True)
    jobs = [("today", today, 1200, 750), ("board", board, 1200, 750), ("vacancy", vacancy, 1200, 750), ("insights", insights, 1200, 750), ("profile", profile, 1200, 750), ("phones", phones, 1200, 750)]
    for n, fn, w, h in jobs:
        for th in ("dark", "light"):
            write(f"{n}-{th}", fn(th == "dark")); p = os.path.join(tmp, f"{n}-{th}.png"); shot(f"{n}-{th}", w, h, 2, p); webp(p, os.path.join(OUTDIR, f"{n}-{th}.webp"))
    for th in ("dark", "light"):
        write(f"banner-{th}", banner(th == "dark")); p = os.path.join(tmp, f"banner-{th}.png"); shot(f"banner-{th}", 1200, 600, 2, p); webp(p, os.path.join(OUTDIR, f"banner-{th}.webp"))
    write("social-preview", social()); shot("social-preview", 1280, 640, 1, os.path.join(OUTDIR, "social-preview.png"))
    print("done")
