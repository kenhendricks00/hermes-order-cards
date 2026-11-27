#!/usr/bin/env python3
"""Render a purchase approval card (or its placed/cancelled pill) as an inline HTML widget.

Usage:
  python order_card.py order.json [-o out.html] [--state pending|approved|placed|cancelled] [--number 123]

order.json keys (all money values are numbers in dollars):
  merchant, domain, icon (optional URL; else letter badge), accent (optional hex)
  items: [{name, detail?, price, qty?, image? (URL), emoji?}]
  subtotal? (defaults to the sum of items)
  lines: [{label, amount}]   fee/discount rows in display order (discounts negative)
  total
  ship_label? ("Ship to" / "Deliver to" / "Pickup at"), ship_name?,
  ship_lines: ["123 Example St", "Springfield, IL 62701, US"], ship_options? [one-line strings]
  pay_brand? (mastercard|visa|amex|discover|card), pay_last4? ("4242"), pay_note? (shown when no last4),
  pay_options? ["Visa .... 1234"]
  order_id (stable id used in the Pay/Cancel prompts), test? (true -> the Pay prompt says do not submit)
  order_number? (shown on the placed/tracking card; --number overrides it)
  stage (required for tracking): confirmed|preparing|on_the_way|delivered
  stage_title?, eta_label?, courier? (literal observed merchant text; omit unknowns)
  updated_at? (observation timestamp), status_source? (brief source label, no private URL)
  Tracking is a static snapshot of discrete stages, not GPS or completion percentage.

Prints the written path. Show it with ::preview{file="<path>"} on its own line
(add height="120" for the placed/cancelled pill).
No network access, no files read besides order.json, nothing stored.
"""
import argparse, html, json, os, sys

E = html.escape

def money(v):
    s = f"${abs(v):,.2f}"
    return ("\u2212" + s) if v < 0 else s

BRAND = {
    "mastercard": '<span class="chip mc"><i></i><i></i></span>',
    "visa": '<span class="chip txt" style="color:var(--foreground);font-style:italic">VISA</span>',
    "amex": '<span class="chip txt" style="color:#2e77bb">AMEX</span>',
    "discover": '<span class="chip txt" style="color:#e55c20">DISC</span>',
}

CSS = """
.gc{--g-bg:color-mix(in srgb,var(--card,transparent) 92%,var(--foreground) 8%);max-width:440px;border-radius:26px;
 background:var(--g-bg);border:1px solid color-mix(in srgb,var(--border) 70%,transparent);padding:18px 20px 18px;
 box-sizing:border-box;line-height:1.35;font-size:16px}
.gc *{box-sizing:border-box}
.hd{display:flex;align-items:center;gap:10px;margin-bottom:18px}
.ic{width:30px;height:30px;border-radius:8px;overflow:hidden;display:grid;place-items:center;font-weight:700;
 font-size:15px;color:#fff;flex:none;box-shadow:0 0 0 1px color-mix(in srgb,var(--foreground) 10%,transparent)}
.ic img{width:100%;height:100%;object-fit:cover}
.mn{font-weight:500;font-size:17px}.dm{color:var(--muted-foreground);font-size:16px}
details{margin:0}summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:10px;padding:2px 0 10px}
summary::-webkit-details-marker{display:none}
.th{display:flex}.th span{width:34px;height:34px;border-radius:9px;margin-right:-6px;display:grid;place-items:center;
 background:color-mix(in srgb,var(--foreground) 92%,transparent);overflow:hidden;font-size:20px;
 box-shadow:0 0 0 2px var(--g-bg)}
.th span img{width:100%;height:100%;object-fit:cover}
.cnt{margin-left:12px;flex:1}.sub{font-variant-numeric:tabular-nums}
.chev{width:9px;height:9px;border-right:1.6px solid var(--muted-foreground);border-bottom:1.6px solid var(--muted-foreground);
 transform:rotate(45deg) translateY(-3px);margin-left:8px;transition:transform .15s}
details[open]>summary .chev{transform:rotate(225deg) translate(-2px,-1px)}
.items{padding:0 0 8px}.it{display:flex;gap:10px;padding:6px 0;font-size:14px}
.it .nm{flex:1}.it .de{color:var(--muted-foreground);font-size:12.5px;display:block}
.row{display:flex;justify-content:space-between;padding:7px 0;color:var(--muted-foreground);font-variant-numeric:tabular-nums}
.row b{font-weight:400;color:var(--foreground);opacity:.85}
.tot{color:var(--foreground);font-weight:600;padding-top:9px}
.tot b{opacity:1;font-weight:600}
.hr{height:1px;background:color-mix(in srgb,var(--border) 90%,transparent);margin:14px 0}
.kv{display:flex;flex-direction:column;gap:6px}
.pk>summary,div.pk{list-style:none;display:grid;grid-template-columns:96px 1fr 14px;gap:8px;align-items:center;
 padding:6px 8px;margin:0 -8px;border-radius:12px}
.pk>summary{cursor:pointer}.pk>summary::-webkit-details-marker{display:none}
.pk>summary:hover{background:color-mix(in srgb,var(--foreground) 6%,transparent)}
.pk .k{color:var(--muted-foreground)}.pk .v2{color:var(--muted-foreground)}
.ops{display:flex;flex-direction:column;gap:4px;margin:4px 0 6px 96px}
.op{all:unset;cursor:pointer;padding:8px 12px;border-radius:10px;font-size:14px;
 background:color-mix(in srgb,var(--foreground) 7%,transparent)}
.op:hover{background:color-mix(in srgb,var(--foreground) 13%,transparent)}
.op.more{color:var(--muted-foreground)}
details.pk[open]>summary .ud{transform:rotate(180deg)}
.ud{width:8px;height:14px;position:relative;opacity:.6}
.ud:before,.ud:after{content:"";position:absolute;left:0;width:6px;height:6px;border-left:1.5px solid var(--foreground);border-top:1.5px solid var(--foreground)}
.ud:before{top:0;transform:rotate(45deg)}.ud:after{bottom:0;transform:rotate(225deg)}
.chip{display:inline-flex;align-items:center;justify-content:center;width:42px;height:26px;border-radius:6px;
 background:color-mix(in srgb,var(--foreground) 12%,transparent);vertical-align:middle;margin-right:10px;font-size:11px;font-weight:800}
.chip.mc i{width:13px;height:13px;border-radius:50%;display:block;background:#eb001b}
.chip.mc i+i{background:#f79e1b;margin-left:-5px;mix-blend-mode:normal;opacity:.95}
.dots{letter-spacing:1px;margin-right:6px}
.btns{display:flex;justify-content:flex-end;gap:10px;margin-top:20px}
.btn{border:none;border-radius:999px;padding:11px 20px;font:inherit;font-size:16px;cursor:pointer}
.cx{background:color-mix(in srgb,var(--foreground) 12%,transparent);color:var(--foreground)}
.py{background:var(--foreground);color:var(--card);font-weight:500}
.btn:active{transform:scale(.97)}
.st{margin-top:18px;text-align:right;color:var(--muted-foreground);font-size:14px}
.st b{color:var(--foreground);font-weight:600}
.btns.done{display:none}
.gc.sent .btns{opacity:.5;pointer-events:none}

/* Grok-style layout: stacked header, items row, labelled Summary / Ship to / Pay with sections. */
.gc{padding:16px 18px 14px;border-radius:22px;font-size:14.5px}
.hd{display:grid;grid-template-columns:22px minmax(0,1fr);column-gap:10px;row-gap:1px;align-items:center;margin-bottom:14px}
.hd .ic{width:22px;height:22px;border-radius:6px;font-size:12px}
.hd .mn{font-size:15px;font-weight:600}
.hd .dm{grid-column:2;font-size:14px}
details.its>summary{padding:2px 0 12px}
.its .th span{width:22px;height:22px;border-radius:5px;margin-right:-5px;font-size:13px;box-shadow:0 0 0 1.5px var(--g-bg)}
.its .cnt{margin-left:11px;font-weight:600;font-size:15px}
.its .chev{margin-right:4px}
details.its[open]{border-bottom:1px solid color-mix(in srgb,var(--foreground) 11%,transparent);margin-bottom:2px}
.its .items{padding:0 0 10px}
.it{display:grid;grid-template-columns:40px minmax(0,1fr) auto;gap:12px;align-items:center;padding:5px 0;font-size:14.5px}
.it .ti{width:40px;height:40px;border-radius:8px;overflow:hidden;display:grid;place-items:center;font-size:22px;
 background:color-mix(in srgb,var(--foreground) 92%,transparent)}
.it .ti img{width:100%;height:100%;object-fit:cover}
.it .nm{min-width:0}.it .n1{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.it .de{display:block;color:var(--muted-foreground);font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.it .pr{font-variant-numeric:tabular-nums}
.sec{display:grid;grid-template-columns:92px minmax(0,1fr);gap:0 8px;padding:12px 0}
.sec+.sec,.sec.top{border-top:1px solid color-mix(in srgb,var(--foreground) 11%,transparent)}
.sec>.k{color:var(--muted-foreground);padding-top:1px}
.sv .row{padding:3px 0 4px;color:var(--foreground)}
.sv .row b{opacity:1}
.sv .tot{padding-top:4px;font-weight:600}
.sec.pkw{display:block;padding:6px 0}
.pk>summary,div.pk{grid-template-columns:92px minmax(0,1fr) 14px;padding:6px 8px;align-items:start}
.pk .ud{align-self:center}.pk .k{padding-top:1px}
.pk .v2{overflow-wrap:anywhere}
.ops{margin-left:100px}
.chip{width:32px;height:22px;border-radius:5px;margin-right:9px;background:color-mix(in srgb,var(--foreground) 8%,transparent);
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--foreground) 14%,transparent)}
.chip.mc i{width:10px;height:10px}.chip.mc i+i{margin-left:-4px}
.dots{letter-spacing:.5px;margin-right:5px}
.ft{color:var(--muted-foreground);font-size:13.5px;padding-top:12px;border-top:1px solid color-mix(in srgb,var(--foreground) 11%,transparent)}
.btns{margin-top:12px}
"""

DONE_CSS = """
.gc.done{padding:0;border-radius:26px}
.gc.done>summary.pill{list-style:none;cursor:pointer;display:flex;align-items:center;gap:10px;padding:16px 20px}
.gc.done>summary.pill::-webkit-details-marker{display:none}
.gc.done .st2{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.gc.done[open]>summary.pill .ud{height:16px}
.gc.done[open]>summary.pill .ud:before{transform:rotate(225deg);top:-1px}
.gc.done[open]>summary.pill .ud:after{transform:rotate(45deg);bottom:-1px}
.gc.done .body{padding:4px 20px 16px}
.gc.done .body>.hd{display:none}
"""

# Pill text colour follows the pill's real background, so hosts that don't define --card
# (e.g. some mobile apps) don't end up with white text on a white button.
CONTRAST_JS = """<script>(function(){function fix(){document.querySelectorAll('.py,.xp,.sp,.sd').forEach(b=>{
 const m=getComputedStyle(b).backgroundColor.match(/[\\d.]+/g);if(!m||m.length<3||(m[3]!==undefined&&+m[3]<0.5))return;
 const L=(0.299*m[0]+0.587*m[1]+0.114*m[2])/255;const c=L>0.6?'#0b0b0c':'#ffffff';
 b.style.color=c;b.querySelectorAll('.chev').forEach(v=>v.style.borderColor=c)})}
addEventListener('DOMContentLoaded',fix);addEventListener('load',fix);setTimeout(fix,300)})()</script>"""

# Hermes inline previews size from documentElement.scrollHeight, which never drops below the frame's
# current height. Report the card's real height through the documented inline-preview size message
# (token read from the host's injected script) so collapsing never leaves a gap. No token, no message.
FIT_JS = """<script>(function(){
function tok(){for(const s of document.scripts){const m=/var t=("[^"]+")/.exec(s.textContent||'');
 if(m&&/hermes-inline-preview-size/.test(s.textContent))return JSON.parse(m[1]);}return null}
function fit(){const t=tok();const el=document.querySelector('.gc');if(!t||!el)return;
 const h=Math.ceil(el.getBoundingClientRect().bottom+window.scrollY+2);
 if(Math.abs(window.innerHeight-Math.max(120,h))>2)parent.postMessage({type:'hermes-inline-preview-size',token:t,height:h},'*')}
addEventListener('load',()=>{fit();[100,300,700,1500].forEach(ms=>setTimeout(fit,ms))});
addEventListener('resize',()=>setTimeout(fit,50));
document.addEventListener('toggle',()=>{requestAnimationFrame(fit);setTimeout(fit,250)},true);
if(window.ResizeObserver){const ro=new ResizeObserver(()=>fit());const go=()=>{const el=document.querySelector('.gc');el&&ro.observe(el)};document.readyState==='loading'?addEventListener('DOMContentLoaded',go):go()}
})()</script>"""
CONTRAST_JS = CONTRAST_JS + FIT_JS

STAGES = ["confirmed", "preparing", "on_the_way", "delivered"]
STAGE_TITLE = {"confirmed": "Confirmed!", "preparing": "Preparing your order", "on_the_way": "On the way", "delivered": "Delivered"}
TRACK_CSS = """
.gc.tk{padding:0;border-radius:26px}
.gc.tk>summary{list-style:none;cursor:pointer;display:block;padding:18px 20px 20px}
.gc.tk>summary::-webkit-details-marker{display:none}
.tk .hd{display:grid;grid-template-columns:30px minmax(0,1fr) auto;align-items:center;gap:2px 10px;margin:0 0 18px}
.tk .hd .ic{grid-row:1 / 3;width:30px;height:30px;font-size:15px}
.tk .hd .mn{min-width:0;overflow-wrap:anywhere}
.tk .hd .dm{grid-row:2;grid-column:2 / -1;min-width:0;overflow-wrap:anywhere}
.tk .eta{grid-column:3;grid-row:1;font-weight:500;max-width:150px;text-align:right;overflow-wrap:anywhere}
.tk h3{margin:0 0 6px;font-size:19px;font-weight:600}
.tk .what{color:var(--muted-foreground);line-height:1.45}
.tk .onum{color:var(--muted-foreground);opacity:.75;margin-top:6px}
.tk .by{color:var(--muted-foreground);font-size:13.5px;margin-top:2px}
.bar{display:flex;align-items:center;gap:0;margin-top:20px}
.bar .nd{width:30px;height:30px;border-radius:50%;display:grid;place-items:center;flex:none;color:var(--muted-foreground);
 box-shadow:inset 0 0 0 1.5px color-mix(in srgb,var(--foreground) 18%,transparent)}
.bar .nd.on{background:#22a06b;color:#fff;box-shadow:none}
.bar .nd.cur{width:36px;height:36px}
.bar .ln{flex:1;height:6px;background:color-mix(in srgb,var(--foreground) 14%,transparent)}
.bar .ln.on{background:#22a06b}
.bar .ln:first-of-type{border-radius:3px 0 0 3px}
.tk .body{padding:0 20px 18px}
.tk .upd{color:var(--muted-foreground);font-size:12.5px;margin-top:10px}
"""
SEND_I = '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M21 3 3 10.5l7.5 3L14 21z"/><path d="m10.5 13.5 4-4"/></svg>'
TAG_I = '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9zm5-5.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z"/></svg>'
BAG_I = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M5 8h14l-1 12H6z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/></svg>'
CAR_I = '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M5 16V11l2-5h10l2 5v5z"/><circle cx="8" cy="16.5" r="1.6"/><circle cx="16" cy="16.5" r="1.6"/></svg>'
HOME_I = '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M4 11 12 4l8 7v9h-5v-6H9v6H4z"/></svg>'


def render_tracking(o, icon, merchant, thumbs, count, subtotal, rows_items, lines, total):
    stage = o.get("stage")
    if stage not in STAGES:
        raise SystemExit(f"stage must be one of {STAGES}")
    k = STAGES.index(stage)
    # Four equal milestones indicate discrete reported stages, not distance or time.
    markers = []
    for index, (name, glyph) in enumerate(zip(STAGES, (TAG_I, BAG_I, CAR_I, HOME_I))):
        if index:
            markers.append(f'<span class="ln{" on" if index <= k else ""}"></span>')
        classes = "nd" + (" on" if index <= k else "") + (" cur" if index == k else "")
        markers.append(f'<span class="{classes}" title="{E(STAGE_TITLE[name])}">{glyph}</span>')
    bar = '<div class="bar" aria-label="Order stages">' + ''.join(markers) + '</div>'
    bar += f'<div class="upd">Stage indicator: {k + 1} of 4 stages (not distance or time)</div>'
    items = o.get("items", [])
    first = items[0]["name"] if items else "Your order"
    first_qty = int(items[0].get("qty", 1)) if items else 0
    more = count - first_qty
    what = (f"{first_qty}× " if first_qty > 1 else "") + E(first)
    what += f" and {more} more" if more > 0 else ""
    home_on = k == 3
    eta = o.get("eta_label") or ("Delivered" if home_on else "")
    num = f'<div class="onum">Order {E(str(o["order_number"]))}</div>' if o.get("order_number") else ""
    by = f'<div class="by">{E(o["courier"])}</div>' if o.get("courier") else ""
    upd = f'<div class="upd">Observed {E(o["updated_at"])}</div>' if o.get("updated_at") else ""
    if o.get("status_source"):
        upd += f'<div class="upd">Source: {E(o["status_source"])}</div>'
    return f"""<style>{CSS}{DONE_CSS}{TRACK_CSS}</style>
<details class="gc tk"><summary>
 <div class="hd">{icon}<span class="mn">{E(merchant)}</span><span class="dm">{E(o.get("domain",""))}</span><span class="eta">{E(eta)}</span></div>
 <h3>{E(o.get("stage_title") or STAGE_TITLE[stage])}</h3><div class="what">{what}</div>{num}{by}
 {bar}</summary>
 <div class="body"><details><summary><span class="th">{thumbs}</span><span class="cnt">{count} item{'s' if count!=1 else ''}</span>
  <span class="sub">{money(subtotal)}</span><span class="chev"></span></summary><div class="items">{rows_items}</div></details>
 {lines}
 <div class="row tot"><span>Total</span><b>{money(total)}</b></div>{upd}</div>
</details>{CONTRAST_JS}"""


def _strip_style(out):
    return out.split("</style>", 1)[1].strip() if "</style>" in out else out


def after_tap(o, state):
    """Pending card only: swap to the next card the moment Pay or Cancel is tapped.

    Pay becomes the 'Order submitted' card (approval sent, nothing placed yet) and
    Cancel becomes the 'Cancelled' pill, so the chat never shows a frozen card. The
    agent still re-renders the confirmed state once the merchant answers.
    """
    if state != "pending":
        return ""
    clean = {k: v for k, v in o.items() if k not in ("order_number",)}
    return (f"<style>{DONE_CSS}</style>"
            f'<template id="oc-approved">{_strip_style(render(clean, "approved"))}</template>'
            f'<template id="oc-cancelled">{_strip_style(render(clean, "cancelled"))}</template>'
            """<script>(function(){const gc=document.getElementById('gc');if(!gc)return;
const swap=k=>setTimeout(()=>{const t=document.getElementById('oc-'+k);if(!t||gc.dataset.done)return;gc.dataset.done='1';
 const f=t.content.cloneNode(true);f.querySelectorAll('script').forEach(x=>x.remove());gc.replaceWith(f)},120);
gc.querySelectorAll('.btn.py').forEach(b=>b.addEventListener('click',()=>swap('approved')));
gc.querySelectorAll('.btn.cx').forEach(b=>b.addEventListener('click',()=>swap('cancelled')));})()</script>""")


def render(o, state):
    merchant = o.get("merchant", "Order")
    accent = o.get("accent", "#444")
    icon = (f'<div class="ic"><img src="{E(o["icon"])}" alt=""></div>' if o.get("icon")
            else f'<div class="ic" style="background:{E(accent)}">{E(merchant[:1])}</div>')
    items = o.get("items", [])
    count = sum(int(i.get("qty", 1)) for i in items)
    subtotal = o.get("subtotal", round(sum(i["price"] * int(i.get("qty", 1)) for i in items), 2))
    thumbs = "".join(
        f'<span><img src="{E(i["image"])}" alt=""></span>' if i.get("image") else f'<span>{E(i.get("emoji","\U0001F6CD"))}</span>'
        for i in items[:4])
    def thumb(i):
        return (f'<span class="ti"><img src="{E(i["image"])}" alt=""></span>' if i.get("image")
                else f'<span class="ti">{E(i.get("emoji", "\U0001F6CD"))}</span>')
    rows_items = "".join(
        f'<div class="it">{thumb(i)}<span class="nm"><span class="n1">'
        f'{("%d\u00d7 " % int(i["qty"])) if int(i.get("qty", 1)) > 1 else ""}{E(i["name"])}</span>'
        f'{("<span class=de>" + E(i["detail"]) + "</span>") if i.get("detail") else ""}</span>'
        f'<span class="pr">{money(i["price"] * int(i.get("qty", 1)))}</span></div>' for i in items)
    lines = "".join(f'<div class="row"><span>{E(l["label"])}</span><b>{money(l["amount"])}</b></div>'
                    for l in o.get("lines", []))
    oid = o.get("order_id", "order")
    pending = state == "pending"

    def picker(key, label, value_html, options, other_label, other_prompt):
        # A tappable row: opens a list of alternatives; each sends a prompt back to the agent.
        if not pending:
            return f'<div class="pk"><span class="k">{E(label)}</span><span>{value_html}</span><span></span></div>'
        opts = "".join(
            f'<button class="op" data-hermes-send="{E(op["prompt"])}">{E(op["label"])}</button>' for op in options)
        opts += f'<button class="op more" data-hermes-send="{E(other_prompt)}">{E(other_label)}</button>'
        return (f'<details class="pk" name="pk-{key}"><summary><span class="k">{E(label)}</span>'
                f'<span>{value_html}</span><span class="ud"></span></summary><div class="ops">{opts}</div></details>')

    ship = o.get("ship_lines") or []
    ship_html = ""
    if ship:
        if o.get("ship_name"):
            first, rest = E(o["ship_name"]), f'<div class="v2">{E(", ".join(ship))}</div>'
        else:
            first, rest = E(ship[0]), "".join(f'<div class="v2">{E(x)}</div>' for x in ship[1:])
        ship_opts = [{"label": a, "prompt": f"For order {oid} with {merchant}, change the delivery address to {a} and send me the updated card."}
                     for a in o.get("ship_options", [])]
        ship_html = picker("ship", o.get("ship_label", "Ship to"), f"<div>{first}</div>{rest}", ship_opts,
                           "Use a different address\u2026",
                           f"For order {oid} with {merchant}, I want to deliver to a different address. Ask me which one.")
    pay = ""
    pay_opts = [{"label": c, "prompt": f"For order {oid} with {merchant}, pay with {c} instead and send me the updated card."}
                for c in o.get("pay_options", [])]
    if o.get("pay_last4"):
        val = (f'{BRAND.get(o.get("pay_brand","card"), "<span class=chip>CARD</span>")}'
               f'<span class="dots">\u2022\u2022\u2022\u2022</span>{E(o["pay_last4"])}')
        pay = picker("pay", "Pay with", val, pay_opts, "Use a different card\u2026",
                     f"For order {oid} with {merchant}, I want to pay with a different card. Help me add it through the Hermes vault, never in chat.")
    elif o.get("pay_note"):
        pay = picker("pay", "Pay with", f'<span class="v2">{E(o["pay_note"])}</span>', pay_opts, "Add a card\u2026",
                     f"For order {oid} with {merchant}, help me save a payment card in the Hermes vault, never in chat.")
    total = o["total"]
    test = " (TEST RUN: do not submit the order)" if o.get("test") else ""
    pay_prompt = f"Approved: place order {oid} with {merchant} and pay {money(total)}.{test}"
    cancel_prompt = f"Cancel order {oid} with {merchant}; do not place it."
    if state == "placed":
        footer = f'<div class="st"><b>Order placed</b> \u00b7 {money(total)}</div>'
    elif state == "cancelled":
        footer = '<div class="st">Cancelled \u00b7 nothing was charged</div>'
    elif state == "approved":
        footer = '<div class="ft">Order submitted</div>'
    else:
        footer = (f'<div class="btns"><button class="btn cx" data-hermes-send="{E(cancel_prompt)}">Cancel</button>'
                  f'<button class="btn py" data-hermes-send="{E(pay_prompt)}">Pay {money(total)}</button></div>')

    n_items = f"{count} item{'s' if count != 1 else ''}"
    def grok_body(footer_html, kv_html):
        return (f'<div class="hd">{icon}<span class="mn">{E(merchant)}</span><span class="dm">{E(o.get("domain", ""))}</span></div>'
                f'<details class="its"><summary><span class="th">{thumbs}</span><span class="cnt">{n_items}</span>'
                f'<span style="flex:1"></span><span class="chev"></span></summary><div class="items">{rows_items}</div></details>'
                f'<div class="sec"><span class="k">Summary</span><div class="sv">'
                f'<div class="row"><span>{n_items}</span><b>{money(subtotal)}</b></div>{lines}'
                f'<div class="row tot"><span>Total</span><b>{money(total)}</b></div></div></div>'
                f'{kv_html}{footer_html}')
    kv = "".join(f'<div class="sec pkw">{x}</div>' for x in (ship_html, pay) if x)
    if state == "tracking":
        return render_tracking(o, icon, merchant, thumbs, count, subtotal, rows_items, lines, total)
    if state in ("placed", "cancelled"):
        num = str(o.get("order_number") or "")
        if num and not num.startswith("#"):
            num = "#" + num
        status = (f"Order placed \u00b7 {E(num)}" if state == "placed" and num
                  else "Order placed" if state == "placed" else "Cancelled \u00b7 not charged")
        inner = grok_body("", kv)
        return f"""<style>{CSS}{DONE_CSS}</style>
<details class="gc done"><summary class="pill">{icon}<span class="mn">{E(merchant)}</span><span class="dm st2">{status}</span><span class="ud"></span></summary>
 <div class="body">{inner}</div>
</details>{CONTRAST_JS}"""
    return f"""<style>{CSS}</style>
<div class="gc" id="gc">{grok_body(footer, kv)}</div>
<script>document.querySelectorAll('#gc .btn').forEach(b=>b.addEventListener('click',()=>{{document.getElementById('gc').classList.add('sent')}}));</script>
{CONTRAST_JS}{after_tap(o, state)}"""

def main():
    ap = argparse.ArgumentParser(description="Render an order approval card as inline HTML.")
    ap.add_argument("order_json")
    ap.add_argument("-o", "--out")
    ap.add_argument("--state", default="pending", choices=["pending", "approved", "placed", "tracking", "cancelled"])
    ap.add_argument("--stage", choices=STAGES, help="tracking: confirmed, preparing, on_the_way, delivered")
    ap.add_argument("--eta", help='tracking: header text, e.g. "Arriving Thu, Nov 26"')
    ap.add_argument("--courier", help='tracking: e.g. "Courier is delivering"')
    ap.add_argument("--updated", help='tracking: e.g. "1:42 PM"')
    ap.add_argument("--number", help="merchant order number shown on the placed card")
    a = ap.parse_args()
    o = json.load(open(a.order_json, encoding="utf-8"))
    if a.number:
        o["order_number"] = a.number
    for key, val in (("stage", a.stage), ("eta_label", a.eta), ("courier", a.courier), ("updated_at", a.updated)):
        if val:
            o[key] = val
    calc = round(sum(i["price"] * int(i.get("qty", 1)) for i in o.get("items", [])) + sum(l["amount"] for l in o.get("lines", [])), 2)
    if abs(calc - o["total"]) > 0.011:
        print(f"WARNING: items+lines = {calc:.2f} but total = {o['total']:.2f}", file=sys.stderr)
    out = a.out or os.path.splitext(a.order_json)[0] + ".html"
    open(out, "w", encoding="utf-8").write(render(o, a.state))
    print(os.path.abspath(out))

if __name__ == "__main__":
    main()
