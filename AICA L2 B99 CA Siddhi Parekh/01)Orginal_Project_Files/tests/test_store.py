import unittest, sqlite3, json
from peerlens.store import Store,authenticate,DEMO_USER,paise,lakh,date_iso,fiscal_years,indian_number,ROOT

class StoreTests(unittest.TestCase):
    def setUp(self): self.s=Store()
    def tearDown(self): self.s.db.close()
    def new_branch(self): return dict(name='Demo New Branch',city='Demo City',state='Demo State',address='Fictional address',head='Demo Head',staff=0,is_ho=False,assurance_status='unknown')
    def new_partner(self,branch='B1'):return dict(name='Demo Partner',membership_no='DEMO-X',role='Audit Partner',branch_id=branch,joined_on='2024-04-01',left_on=None,assurance_status='yes')
    def financial(self):return dict(total_pu_revenue='10.1234567',assurance_function_revenue='3',revenue_from_assurance_clients='5',tax_paise='2',other_paise='5.1234567',staff='0',articles='')
    def test_demo_login(self):
        self.assertTrue(authenticate(DEMO_USER,'demopass'));self.assertFalse(authenticate(DEMO_USER,'wrong'));self.assertFalse(authenticate('wrong','demopass'))
    def test_seed(self):
        self.assertEqual(self.s.metrics(),dict(partners=5,branches=3,years=3,expected=15,fixture=1500,imported=0,validated=0));self.assertEqual(self.s.project()['mode'],'demo');self.assertEqual(self.s.db.execute('SELECT COUNT(*) FROM udin').fetchone()[0],0)
    def test_profile_update(self):
        data=self.s.project();data['pu_name']='Demo Edited LLP';self.s.profile_save(data);self.assertEqual(self.s.project()['pu_name'],'Demo Edited LLP')
    def test_period_changes(self):
        data=self.s.project();data.update(review_start='2023-04-01',review_end='2026-03-31');self.s.profile_save(data);self.assertEqual([x['fy'] for x in self.s.years()],['2023-24','2024-25','2025-26']);self.assertIsNone(self.s.finance()[-1]['total_pu_revenue']);self.assertEqual(self.s.metrics()['fixture'],1500-sum([118,96,97,72,98]));self.assertEqual(self.s.metrics()['expected'],15)
    def test_invalid_dates(self):
        with self.assertRaises(ValueError):date_iso('31-02-2024')
        with self.assertRaises(ValueError):fiscal_years('2025-03-31','2024-04-01')
        self.assertEqual(date_iso('29-02-2024'),'2024-02-29')
    def test_partner_lifecycle(self):
        d=self.new_partner();id=self.s.partner_save(d);self.assertEqual(self.s.metrics()['partners'],6);self.assertEqual(self.s.metrics()['expected'],16);d['name']='Demo Edited';d['left_on']='2024-08-01';self.s.partner_save(d,id);self.assertEqual(next(x for x in self.s.partners() if x['id']==id)['name'],'Demo Edited');self.s.partner_delete(id);self.assertEqual(self.s.metrics()['partners'],5)
    def test_partner_no_fixed_limit(self):
        for i in range(30):
            d=self.new_partner();d['membership_no']=f'DEMO-{i}';self.s.partner_save(d)
        self.assertEqual(self.s.metrics()['partners'],35)
    def test_partner_duplicate(self):
        d=self.new_partner();d['membership_no']='0xxx01';
        with self.assertRaises(ValueError):self.s.partner_save(d)
        self.assertEqual(self.s.metrics()['partners'],5)
    def test_partner_invalid_date(self):
        d=self.new_partner();d['left_on']='2023-01-01'
        with self.assertRaises(ValueError):self.s.partner_save(d)
    def test_branch_lifecycle(self):
        d=self.new_branch();id=self.s.branch_save(d);self.assertEqual(self.s.metrics()['branches'],4);d['name']='Demo Renamed';self.s.branch_save(d,id);self.assertEqual(next(b for b in self.s.branches() if b['id']==id)['name'],'Demo Renamed');self.s.branch_delete(id);self.assertEqual(self.s.metrics()['branches'],3)
    def test_branch_relationship(self):
        id=self.s.branch_save(self.new_branch());p=self.s.partner_save(self.new_partner(id));
        with self.assertRaises(ValueError):self.s.branch_delete(id)
        self.s.partner_delete(p);self.s.branch_delete(id)
    def test_ho_protection(self):
        d=self.new_branch();d['is_ho']=True
        with self.assertRaises(ValueError):self.s.branch_save(d)
        with self.assertRaises(ValueError):self.s.branch_delete('B1')
    def test_finance_exact(self):
        self.s.finance_save('2022-23',self.financial());f=self.s.finance()[0];self.assertEqual(f['total_pu_revenue'],101234567);self.assertEqual(f['staff'],0);self.assertIsNone(f['articles']);self.assertEqual(lakh(f['total_pu_revenue']),'10.1234567')
    def test_finance_negative_and_excess(self):
        for key,value in [('total_pu_revenue','-2'),('revenue_from_assurance_clients','100'),('tax_paise','9'),('staff','-1')]:
            d=self.financial();d[key]=value
            with self.assertRaises(ValueError):self.s.finance_save('2022-23',d)
        self.assertEqual(self.s.finance()[0]['total_pu_revenue'],paise('572'))
    def test_money_validation(self):
        self.assertEqual(paise('1,234.5678912'),12345678912);self.assertEqual(paise('0'),0);self.assertIsNone(paise(''));self.assertEqual(indian_number(12345678),'1,23,45,678')
        for v in ['NaN','Infinity','-1','0.00000001','not a number']:
            with self.assertRaises(ValueError):paise(v)
    def test_audit_and_integrity(self):
        self.s.log('Demo login');self.s.partner_save(self.new_partner());events=self.s.rows('SELECT * FROM audit_event ORDER BY id');self.assertEqual(len(events),2);self.assertEqual(events[1]['previous_digest'],events[0]['digest']);self.assertNotIn('Demo Partner',events[1]['detail_redacted']);self.assertEqual(self.s.db.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(self.s.db.execute('PRAGMA foreign_key_check').fetchall(),[])
    def test_session_separation(self):
        self.s.partner_save(self.new_partner());other=Store();self.assertEqual(other.metrics()['partners'],5);other.db.close()
    def test_rule_catalog(self):
        r=json.loads((ROOT/'resources/rules_baseline.json').read_text());self.assertEqual(len({x['id'] for x in r['rules']}),12);self.assertIn('not_professionally_approved',r['approval_status']);self.assertEqual(len(r['minimum_bands']),6)

if __name__=='__main__':unittest.main(verbosity=2)
