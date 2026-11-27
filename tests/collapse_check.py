"""Browser check: Pay and Cancel swap the order card right away (local Edge, offline)."""
import importlib.util, json, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('oc', ROOT / 'skills/order-cards/scripts/order_card.py')
oc = importlib.util.module_from_spec(spec); spec.loader.exec_module(oc)
order = json.loads((ROOT / 'skills/order-cards/examples/demo-order.json').read_text(encoding='utf-8'))
W = ('<!doctype html><meta charset="utf-8"><style>:root{color-scheme:dark;--foreground:#f2f2f2;--muted-foreground:#9a9a9f;'
     '--border:#2c2c2e;--card:#1c1c1e}body{margin:0;padding:14px;background:#141414;font-family:Segoe UI,sans-serif;width:560px}</style>')
tmp = Path(tempfile.mkdtemp()) / 'card.html'
tmp.write_text(W + oc.render(order, 'pending'), encoding='utf-8')
with sync_playwright() as p:
    b = p.chromium.launch(channel='msedge', headless=True)
    g = b.new_page(viewport={'width': 600, 'height': 1200})
    g.route('http*://**', lambda r: r.abort())
    errs = []; g.on('pageerror', lambda e: errs.append(str(e)))
    g.goto(tmp.as_uri()); g.click('#gc .btn.py'); g.wait_for_timeout(400)
    assert g.locator('.btn').count() == 0 and 'Order submitted' in g.locator('body').text_content()
    assert 'Order placed' not in g.locator('body').text_content()
    print('PASS Pay -> Order submitted, buttons gone')
    g.goto(tmp.as_uri()); g.click('#gc .btn.cx'); g.wait_for_timeout(400)
    d = g.locator('details.gc.done')
    assert d.count() == 1 and 'Cancelled' in d.locator(':scope > summary').text_content()
    d.locator(':scope > summary').click(); g.wait_for_timeout(150); assert d.evaluate('e=>e.open')
    print('PASS Cancel -> Cancelled pill, expands')
    g.goto(tmp.as_uri()); g.locator('.its > summary').click(); g.wait_for_timeout(100)
    assert g.locator('#gc').count() == 1 and g.locator('.btn').count() == 2
    print('PASS items toggle leaves the card pending')
    assert not errs, errs; print('PASS zero page errors'); b.close()
