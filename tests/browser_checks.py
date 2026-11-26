"""Local-only Playwright checks. Run with the installed Playwright venv Python."""
import json
from pathlib import Path
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).parent))
from test_order_card import card, DEMO, ROOT
from playwright.sync_api import sync_playwright


def wrapper(fragment, dark, has_card):
    fg, bg, muted = ('#fafafa', '#171717', '#aaa') if dark else ('#151515', '#fff', '#666')
    return f'''<!doctype html><meta charset="utf-8"><style>:root{{--foreground:{fg};--muted-foreground:{muted};--border:{muted};{('--card:'+bg+';') if has_card else ''}}}body{{margin:16px;background:{bg};color:{fg};font-family:Arial,sans-serif}}</style>{fragment}'''


def main():
    checks = 0
    with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
        browser = p.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=1)
        # Prevent fixture image loads from reaching any remote host.
        page.route('http://**/*', lambda r: r.abort())
        page.route('https://**/*', lambda r: r.abort())
        for dark in (False, True):
            for has_card in (False, True):
                for state in ('pending', 'approved', 'placed', 'cancelled', *card.STAGES):
                    tracking = state in card.STAGES
                    order = dict(DEMO, stage=state, eta_label='Arriving 12:30 PM', order_number='1042', updated_at='12:10 PM', status_source='Demo merchant status page')
                    fragment = card.render(order, 'tracking' if tracking else state)
                    path = Path(tmp) / 'check.html'
                    path.write_text(wrapper(fragment, dark, has_card), encoding='utf-8')
                    page.goto(path.as_uri())
                    page.wait_for_timeout(350)
                    assert page.locator('.gc').bounding_box()['width'] <= 358
                    if state == 'pending':
                        colors = page.locator('.py').evaluate('(e)=>({fg:getComputedStyle(e).color,bg:getComputedStyle(e).backgroundColor})')
                        expected_fg = 'rgb(255, 255, 255)' if not dark else 'rgb(11, 11, 12)'
                        assert colors['fg'] == expected_fg, (dark, has_card, colors)
                        # Buttons send prompts; this does not test Hermes transport or any checkout.
                        assert page.locator('.py').get_attribute('data-hermes-send').startswith('Approved: place order')
                        page.locator('.py').click()
                        assert page.locator('#gc').evaluate('(e)=>e.classList.contains("sent")')
                        assert page.locator('details.pk').count() >= 1
                        page.locator('details.pk > summary').first.click()
                        assert page.locator('details.pk').first.evaluate('(e)=>e.open')
                        assert page.locator('details.pk .op').first.is_visible()
                    if not tracking:
                        # Grok-style sections: labelled rows with visible dividers, item list expands.
                        assert page.locator('.sec > .k').first.text_content() == 'Summary'
                        if state in ('placed', 'cancelled'):
                            page.locator('details.gc > summary').click()
                        its = page.locator('details.its')
                        its.locator('summary').click(); assert its.evaluate('(e)=>e.open')
                        assert page.locator('.it .ti').count() == len(DEMO['items'])
                        its.locator('summary').click()
                        if state in ('placed', 'cancelled'):
                            page.locator('details.gc > summary').click()
                    if state == 'approved':
                        assert page.locator('.ft').inner_text() == 'Order submitted'
                    if state in ('placed', 'cancelled') or tracking:
                        assert not page.locator('details.gc').evaluate('(e)=>e.open')
                        page.locator('details.gc > summary').click()
                        assert page.locator('details.gc').evaluate('(e)=>e.open')
                        assert page.locator('.body .tot').is_visible()
                        page.locator('details.gc > summary').click()
                        assert not page.locator('details.gc').evaluate('(e)=>e.open')
                    checks += 1
        # Browser parsing must keep untrusted labels as text, not HTML.
        bad = '<img src=x onerror="window.pwned=1"> & sample'
        order = dict(DEMO, stage='preparing', merchant=bad, stage_title=bad,
                     order_number=bad, eta_label=bad, courier=bad,
                     updated_at=bad, status_source=bad,
                     items=[{'name': bad, 'price': 1, 'qty': 3}])
        path = Path(tmp) / 'escape.html'
        path.write_text(wrapper(card.render(order, 'tracking'), False, False), encoding='utf-8')
        page.goto(path.as_uri())
        assert page.locator('img').count() == 0
        assert page.evaluate('window.pwned') is None
        assert page.locator('h3').inner_text() == bad
        assert page.locator('.what').inner_text() == '3× ' + bad
        page.locator('details.gc > summary').click()
        assert page.locator('.upd').last.inner_text() == 'Source: ' + bad
        # Desktop and print smoke checks are separate from the phone matrix.
        page.set_viewport_size({'width': 1280, 'height': 900})
        path.write_text(wrapper(card.render(dict(DEMO, stage='delivered'), 'tracking'), False, True), encoding='utf-8')
        page.reload()
        assert page.locator('.gc').bounding_box()['width'] == 440
        page.locator('details.gc > summary').click()
        assert page.locator('.body .tot').inner_text().endswith(card.money(DEMO['total']))
        page.emulate_media(media='print')
        assert page.locator('.body .tot').is_visible()
        page.pdf(path=str(Path(tmp) / 'print-smoke.pdf'))
        page.emulate_media(media='screen')
        page.set_viewport_size({'width': 390, 'height': 844})
        # Truthful documentation fixture, no real order or live courier data.
        order = dict(DEMO, stage='on_the_way', eta_label='Demo ETA 12:30 PM', order_number='DEMO-1042', updated_at='12:10 PM (demo)', status_source='Demo merchant status page')
        path = Path(tmp) / 'tracking.html'
        path.write_text(wrapper(card.render(order, 'tracking'), True, False), encoding='utf-8')
        page.goto(path.as_uri())
        page.locator('.gc').screenshot(path=str(ROOT / 'docs/tracking.png'))
        browser.close()
    print(f'PASS: {checks} local Chromium phone-layout cases (light/dark, --card present/absent, 8 states); contrast, expansion, prompts and totals visible. Demo tracking screenshot saved.')


if __name__ == '__main__':
    main()
