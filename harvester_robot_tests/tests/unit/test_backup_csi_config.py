"""Preserve existing CSI driver configuration around the LVM backup suite."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'libs' / 'keywords'))
from lvm_driver_keywords import lvm_driver_keywords, LVM_DRIVER_NAME  # noqa E402


class CSIConfigTests(unittest.TestCase):
    def setUp(self):
        self.config = {'other.driver': {'volumeSnapshotClassName': 'other'}}
        self.helper = lvm_driver_keywords.__new__(lvm_driver_keywords)
        self.helper.obj_api = Mock()
        self.helper.obj_api.get_cluster_custom_object.side_effect = (
            lambda **_: {'value': json.dumps(self.config)})
        self.helper.obj_api.patch_cluster_custom_object.side_effect = self.save

    def save(self, **kwargs):
        self.config = json.loads(kwargs['body']['value'])

    def test_restore_preserves_existing_and_concurrent_other_driver_fields(self):
        for previous in (None, {'custom': 'keep', 'volumeSnapshotClassName': 'existing'},
                         {'volumeSnapshotClassName': 'lvm-snapshot'}):
            with self.subTest(previous=previous):
                if previous is None:
                    self.config.pop(LVM_DRIVER_NAME, None)
                else:
                    self.config[LVM_DRIVER_NAME] = deepcopy(previous)
                saved = self.helper.ensure_csi_driver_config()
                self.assertEqual(saved, previous)
                self.config['other.driver']['added'] = 'concurrent update'
                self.helper.restore_csi_driver_config(saved)
                self.assertEqual(self.config.get(LVM_DRIVER_NAME), previous)
                self.assertEqual(self.config['other.driver']['added'], 'concurrent update')

    def test_changed_lvm_entry_is_not_overwritten(self):
        saved = self.helper.ensure_csi_driver_config()
        self.config[LVM_DRIVER_NAME]['volumeSnapshotClassName'] = 'changed-by-user'
        self.helper.obj_api.patch_cluster_custom_object.reset_mock()
        with self.assertRaisesRegex(AssertionError, 'leaving it untouched'):
            self.helper.restore_csi_driver_config(saved)
        self.helper.obj_api.patch_cluster_custom_object.assert_not_called()


if __name__ == '__main__':
    unittest.main()
