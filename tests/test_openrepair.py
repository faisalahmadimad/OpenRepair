import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import openrepair as o


def sample(**sections):
    keys = ('os','cpu','gpu','memory','volumes','disks','battery','battery_capacity','devices')
    return {k: {'ok': True, 'items': sections.get(k, [])} for k in keys}


class DiagnosticsTests(unittest.TestCase):
    def test_percentage(self):
        self.assertEqual(o.percentage(40, 100), 40.0)
        for value in (None, '10', -1, True, float('inf')):
            self.assertIsNone(o.percentage(value, 100))
        self.assertIsNone(o.percentage(10, 0))

    def test_storage_warning(self):
        d = sample(volumes=[{'DeviceID':'C:', 'Size':100, 'FreeSpace':9}])
        self.assertIn('9.0%', o.findings(d)[0]['message'])
        self.assertEqual(o.findings(sample(volumes=[{'Size':100,'FreeSpace':10}])), [])

    def test_disk_status(self):
        d = sample(disks=[{'HealthStatus':'Unhealthy'}, {'HealthStatus':'Unknown'}, {'HealthStatus':'Healthy'}])
        self.assertEqual([x['level'] for x in o.findings(d)], ['warning','info'])

    def test_battery_health(self):
        d = sample(battery_capacity=[{'DesignedCapacity':50000,'FullChargedCapacity':35000}])
        self.assertIn('70.0%', o.findings(d)[0]['message'])
        self.assertIn('70.0%', o.format_report(d,o.findings(d)))

    def test_absent_battery_is_not_warning(self):
        self.assertEqual(o.findings(sample()), [])

    def test_unavailable_section(self):
        d = sample()
        d['disks'] = {'ok':False,'items':[]}
        self.assertIn('not assessed', o.findings(d)[0]['message'])

    def test_device_errors(self):
        d = sample(devices=[{'PNPClass':'Display','ConfigManagerErrorCode':43}])
        self.assertIn('43', o.findings(d)[0]['message'])

    def test_local_export_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(o,'collect',return_value=sample()), patch('builtins.print'):
            path = Path(tmp)/'report.json'
            self.assertEqual(o.main(['--json',str(path)]),0)
            self.assertEqual(json.loads(path.read_text())['version'],o.VERSION)
            self.assertEqual(o.main(['--json',str(path)]),1)

    def test_non_windows(self):
        with patch.object(o.platform,'system',return_value='Linux'):
            with self.assertRaises(RuntimeError): o.collect()

    def test_collector_invalid_json(self):
        with patch.object(o.platform,'system',return_value='Windows'), patch.object(o.subprocess,'run',return_value=o.subprocess.CompletedProcess([],0,'invalid','')):
            with self.assertRaises(RuntimeError): o.collect()

    def test_collector_valid_json(self):
        data=sample()
        with patch.object(o.platform,'system',return_value='Windows'), patch.object(o.subprocess,'run',return_value=o.subprocess.CompletedProcess([],0,json.dumps(data),'')) as run:
            self.assertEqual(o.collect(),data)
            self.assertIn('-NoProfile',run.call_args.args[0])
            self.assertFalse(run.call_args.kwargs.get('shell',False))


if __name__ == '__main__': unittest.main()
