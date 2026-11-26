import copy
import html
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/order-cards/scripts/order_card.py'
spec = importlib.util.spec_from_file_location('order_card', SCRIPT)
card = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card)
DEMO = json.loads((ROOT / 'skills/order-cards/examples/demo-order.json').read_text(encoding='utf-8'))


class OrderCardTests(unittest.TestCase):
    def test_prior_states_and_totals(self):
        for state in ('pending', 'approved', 'placed', 'cancelled'):
            with self.subTest(state=state):
                result = card.render(DEMO, state)
                self.assertIn(card.money(DEMO['total']), result)
                self.assertEqual('data-hermes-send=' in result, state == 'pending')
        pending = card.render(DEMO, 'pending')
        self.assertIn('Approved: place order', pending)
        self.assertIn('Cancel order', pending)
        self.assertIn('TEST RUN: do not submit', pending)
        subtotal = sum(i['price'] * i.get('qty', 1) for i in DEMO['items'])
        self.assertIn(card.money(subtotal), pending)
        for line in DEMO['lines']:
            self.assertIn(card.money(line['amount']), pending)

    def test_grok_layout(self):
        # Summary / Ship to / Pay with sections, item count row inside Summary, submitted footer.
        approved = card.render(DEMO, 'approved')
        count = sum(int(i.get('qty', 1)) for i in DEMO['items'])
        self.assertIn('<span class="k">Summary</span>', approved)
        self.assertIn(f'<div class="row"><span>{count} item', approved)
        self.assertIn('<div class="ft">Order submitted</div>', approved)
        self.assertNotIn('placing order', approved)
        for state in ('pending', 'approved', 'placed', 'cancelled'):
            with self.subTest(state=state):
                out = card.render(DEMO, state)
                self.assertIn('class="its"', out)
                self.assertIn('class="ti"', out)

    def test_card_digits_and_size_message(self):
        out = card.render(dict(DEMO, pay_brand='mastercard', pay_last4='4242'), 'approved')
        self.assertIn('\u2022\u2022\u2022\u2022</span>4242', out)
        # The only frame message is the documented inline preview size report.
        self.assertEqual(out.count('postMessage'), 1)
        self.assertIn("type:'hermes-inline-preview-size'", out)

    def test_four_tracking_stages(self):
        for stage in card.STAGES:
            with self.subTest(stage=stage):
                result = card.render(dict(DEMO, stage=stage), 'tracking')
                self.assertIn(card.STAGE_TITLE[stage], result)
                self.assertNotIn('data-hermes-send=', result)
                self.assertIn('Stage indicator', result)
                self.assertEqual(result.count('class="nd'), 4)
                self.assertNotIn('role="progressbar"', result)

    def test_unsupported_and_missing_stages(self):
        for stage in ('flying', '', None):
            with self.subTest(stage=stage), self.assertRaises(SystemExit):
                card.render(dict(DEMO, stage=stage), 'tracking')
        with self.assertRaises(SystemExit):
            card.render(DEMO, 'tracking')

    def test_missing_optional_tracking_info(self):
        result = card.render(dict(DEMO, stage='confirmed'), 'tracking')
        self.assertNotIn('class="eta">Arriving', result)
        self.assertNotIn('class="by"', result)
        self.assertNotIn('Observed ', result)
        self.assertNotIn('Source: ', result)
        self.assertNotIn('Live tracking', result)

    def test_tracking_summary_quantity(self):
        order = dict(DEMO, stage='preparing', items=[{'name': 'Bagel', 'qty': 3, 'price': 2}, {'name': 'Tea', 'qty': 2, 'price': 1}])
        result = card.render(order, 'tracking')
        self.assertIn('3× Bagel and 2 more', result)
        self.assertIn('5 items', result)
        order['items'] = order['items'][:1]
        self.assertIn('3× Bagel</div>', card.render(order, 'tracking'))

    def test_escape_text(self):
        bad = '<img src=x onerror="alert(1)"> & \'sample\''
        order = copy.deepcopy(DEMO)
        for key in ('merchant', 'domain', 'stage_title', 'order_number', 'eta_label', 'courier', 'updated_at', 'status_source'):
            order[key] = bad
        order['items'][0]['name'] = bad
        order['items'][0]['detail'] = bad
        order['stage'] = 'on_the_way'
        for state in ('pending', 'approved', 'placed', 'cancelled', 'tracking'):
            result = card.render(order, state)
            self.assertNotIn(bad, result)
            self.assertIn(html.escape(bad), result)
        result = card.render(order, 'tracking')
        for cls in ('mn', 'eta', 'by', 'onum', 'upd'):
            self.assertIn(f'class="{cls}"', result)
        self.assertIn('Source: ' + html.escape(bad), result)

    def test_cli_and_invalid_stage(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'card.html'
            base = [sys.executable, str(SCRIPT), str(ROOT / 'skills/order-cards/examples/demo-order.json'), '-o', str(out)]
            run = subprocess.run(base, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue(out.is_file())
            self.assertNotIn('WARNING', run.stderr)
            for stage in card.STAGES:
                run = subprocess.run(base + ['--state', 'tracking', '--stage', stage], capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
            run = subprocess.run(base + ['--state', 'tracking', '--stage', 'flying'], capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)


if __name__ == '__main__':
    unittest.main()
