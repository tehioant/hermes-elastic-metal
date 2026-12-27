import unittest

from scripts.trivy_scan import project, image_ids


class ReportTest(unittest.TestCase):
    def test_only_inventory_count_and_remediation_fields_survive(self):
        finding = {"VulnerabilityID": "CVE-example", "PkgName": "sample",
                   "InstalledVersion": "1", "Severity": "HIGH", "FixedVersion": "2"}
        result = {"Class": "os-pkgs", "Packages": [{"Name": "sample"}],
                  "Vulnerabilities": [dict(finding, Description="private")]}
        self.assertEqual(project({"Metadata": {"Env": "private"}, "Results": [result]}),
                         {"packages": 1, "findings": [finding]})

    def test_empty_inventory_cannot_be_clean(self):
        with self.assertRaises(ValueError):
            project({"Results": []})
    def test_select_persistent_images_once(self):
        digest = 'sha256:' + '1' * 64
        rows = [digest + ' always', digest + ' unless-stopped', 'sha256:' + '2' * 64 + ' no']
        self.assertEqual(image_ids(rows), [digest])

    def test_invalid_or_no_persistent_images_fails_closed(self):
        for rows in ([], ['latest always']):
            with self.assertRaises(ValueError):
                image_ids(rows)
