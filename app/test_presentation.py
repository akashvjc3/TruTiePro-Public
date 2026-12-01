import unittest, copy
from app.presentation import money, display_field_rows, inventory_display, report_stem
from app.backend import demo
from app.reports import case_report,case_html
from app.reconciliation import inventory

class PresentationTests(unittest.TestCase):
    def test_money(self):
        self.assertEqual(money(87744,'EUR'),'EUR 877.44')
        self.assertEqual(money(-1,'USD'),'USD -0.01')
        self.assertEqual(money(9007199254740993,'USD'),'USD 90,071,992,547,409.93')
    def test_invalid_currency_or_type(self):
        self.assertEqual(money(123,'GBP'),'123');self.assertEqual(money(True,'EUR'),'True')
    def test_rows_preserve_raw(self):
        c,p=demo('MULTI',3);r=case_report(c,p,'Rules-only observations');row=r['trace']['claims'][0];before=copy.deepcopy(row)
        fields=display_field_rows(row);self.assertEqual(row,before)
        self.assertIn('EUR 877.44 (87744 minor)',[f['computed'] for f in fields]);self.assertIn('87744',case_html(r))
    def test_currency_mismatch(self):
        row={'claim':{'currency':'USD'},'check':{'computed':{'currency':'EUR'}},'fields':[{'field':'delta_minor','submitted':'10','computed':'20','comparison':'DIFFERENT'}]}
        f=display_field_rows(row)[0];self.assertEqual(f['submitted'],'USD 0.10 (10 minor)');self.assertEqual(f['computed'],'EUR 0.20 (20 minor)')
    def test_accounts_not_money(self):
        c,p=demo('MULTI',3);r=case_report(c,p,'Rules-only observations');row=r['trace']['claims'][1];self.assertEqual(display_field_rows(row),row['fields'])
    def test_inventory(self):
        c,p=demo('MULTI',3);rows=inventory(c);before=copy.deepcopy(rows);a=inventory_display(rows);self.assertEqual(rows,before);self.assertEqual(a[0]['source_amount'],'EUR 51,931.85')
    def test_safe_filename(self):
        r={'case_id':'../../A <B>','source':'Saved AI demo JSON','trace':{'status':'REJECTED'}}
        s=report_stem(r);self.assertNotIn('/',s);self.assertNotIn('.',s);self.assertIn('ai-replay-REJECTED',s);self.assertEqual(s,report_stem(r));r['other']=1;self.assertNotEqual(s,report_stem(r))
