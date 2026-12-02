"""Exercise cleanup failures in Robot's actual suite teardown context."""

from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

try:
    from robot.api import TestSuite as RobotSuite
except ModuleNotFoundError as error:
    if error.name != 'robot':
        raise
    raise unittest.SkipTest('Run these checks in harvester_robot_tests/venv') from error

ROOT = Path(__file__).resolve().parents[2]
STORAGE_STEPS = ['unused', 'disks', 'vg', 'class', 'addon']


class CleanupTests(unittest.TestCase):
    def run_cleanup(self, fail_at='', owned=True, local=False):
        suite = RobotSuite.from_file_system(str(
            ROOT / 'tests/regression/backup/test_vm_backup_third_party.robot'))
        suite.setup.name = 'No Operation'
        suite.resource.variables.create('${CDI_STORAGE_OWNED}',
                                        value=['${TRUE}' if owned else '${FALSE}'])
        suite.tests.clear()
        suite.tests.create('Cleanup fixture').body.create_keyword('No Operation')
        suite.teardown.name = 'Local Suite Teardown' if local else 'Cleanup CDI Storage'
        steps = [
            ('Storage Class Should Be Unused', 'unused'),
            ('Get LVM Test Disks', 'disks'),
            ('Cleanup LVM Volume Groups', 'vg'),
            ('Delete Storage Class', 'class'),
            ('Restore CDI LVM', 'addon'),
            ('Delete image by name', 'image-delete'),
            ('Wait for image deleted by name', 'image-wait'),
            ('Restore LVM CSI Driver Config', 'config'),
        ]
        for name, step in steps:
            keyword = suite.resource.keywords.create(name, args=['@{args}'])
            keyword.body.create_keyword('Log', args=[f'cleanup:{step}'])
            if step == fail_at:
                keyword.body.create_keyword('Fail', args=[f'{step} failed'])

        with TemporaryDirectory() as directory:
            output = Path(directory) / 'output.xml'
            result = suite.run(
                variable=['CDI_STORAGE_CLASS:cdi-test',
                          'CSI_CONFIG_SAVED:True', 'WAIT_TIMEOUT:0s', 'RETRY_INTERVAL:0s'],
                output=str(output), log='NONE', report='NONE',
                stdout=StringIO(), stderr=StringIO(),
            )
            messages = [node.text or '' for node in ET.parse(output).findall('.//msg')]
        calls = [message.removeprefix('cleanup:') for message in messages
                 if message.startswith('cleanup:')]
        return result.suite, calls

    def test_storage_cleanup_stops_at_failure_in_teardown(self):
        for step in STORAGE_STEPS:
            with self.subTest(step=step):
                teardown, calls = self.run_cleanup(fail_at=step)
                self.assertEqual(calls, STORAGE_STEPS[:STORAGE_STEPS.index(step) + 1])
                self.assertTrue(teardown.failed, teardown.message)
                self.assertIn(f'{step} failed', teardown.message)

    def test_only_owned_storage_is_removed(self):
        for owned in (True, False):
            with self.subTest(owned=owned):
                teardown, calls = self.run_cleanup(owned=owned)
                self.assertTrue(teardown.passed, teardown.message)
                self.assertEqual(calls, STORAGE_STEPS if owned else [])

    def test_failed_teardown_preserves_remaining_storage_and_config(self):
        steps = ['image-delete', 'image-wait', *STORAGE_STEPS, 'config']
        for step in ['image-wait', *STORAGE_STEPS]:
            with self.subTest(step=step):
                teardown, calls = self.run_cleanup(fail_at=step, local=True)
                self.assertEqual(calls, steps[:steps.index(step) + 1])
                self.assertTrue(teardown.failed, teardown.message)

    def test_successful_teardown_restores_config_last(self):
        teardown, calls = self.run_cleanup(local=True)
        self.assertTrue(teardown.passed, teardown.message)
        self.assertEqual(calls, ['image-delete', 'image-wait', *STORAGE_STEPS, 'config'])


if __name__ == '__main__':
    unittest.main()
