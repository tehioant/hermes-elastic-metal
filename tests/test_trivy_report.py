import unittest
from scripts import trivy_report as report


class ReportTest(unittest.TestCase):
  def test_duplicate_images_do_not_multiply_alerts_or_expose_metadata(self):
    issue = dict(VulnerabilityID='private', PkgName='private', Severity='HIGH',
                 FixedVersion='2')
    image = {'findings': [issue, issue]}
    data = {'host': {'findings': []}, 'images': {'a': image, 'b': image}}
    keyed = report.inventory(data)
    self.assertEqual(list(keyed.values()), [('high', True, 'images')])
    self.assertNotIn('private', str(keyed))

  def test_baseline_silent_then_escalation_and_resolution_once(self):
    items = {'a': ('critical', False, 'host'), 'b': ('high', True, 'images')}
    first = report.compare(items, None, 100)
    self.assertEqual(first['new'], 0)
    second = report.compare({'b': ('critical', True, 'images')}, first['seen'], 200)
    self.assertEqual((second['new_critical'], second['resolved']), (1, 1))
    third = report.compare({'b': ('critical', True, 'images')}, second['seen'], 300)
    self.assertEqual((third['new'], third['resolved'], third['oldest']), (0, 0, 200))

  def test_only_numeric_alerts_and_no_repeat_after_delivery(self):
    stats = dict(stamp=100, new_critical=2, new_high=1, new_fixable_high=1,
                 resolved=0, medium=3, private='never forward')
    msg, sent = report.notice(stats, {}, False, 100)
    self.assertIn('2 critical', msg)
    self.assertNotIn('never forward', msg)
    self.assertEqual(report.notice(stats, sent, False, 110)[0], '')
    warning, failed = report.notice(stats, sent, True, 120)
    self.assertTrue(warning)
    self.assertFalse(report.notice(stats, failed, True, 130)[0])
    self.assertTrue(report.notice(stats, failed, False, 140)[0])

  def test_reject_private_metric_keys_and_non_integer_values(self):
    for unexpected in ({'private_identifier': 1}, {'rank1': 'private'}, {'high': -1}):
      with self.subTest(unexpected=unexpected), self.assertRaises(ValueError):
        report.validate(unexpected)
