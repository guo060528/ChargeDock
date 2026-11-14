import unittest

import rapoo_proto
import vgn_proto
import json
import tempfile
from pathlib import Path

from core import (AlertPolicy, Reading, defaults, load_last, merge_reading,
                  save_last, validate_config)


def reading(level, key="mouse", charging=False, error=""):
    return Reading(key, key, key, level, charging, error=error)


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.policy, self.config = AlertPolicy(), defaults()

    def test_first_low_reading_and_equality(self):
        for level in (0, 10, 20):
            self.assertEqual(len(AlertPolicy().evaluate([reading(level)], self.config)), 1)
        self.assertEqual(self.policy.evaluate([reading(21)], self.config), [])

    def test_repeated_polls_do_not_repeat_alert(self):
        self.policy.evaluate([reading(20)], self.config)
        for level in (19, 18, 15, 1, 0):
            self.assertEqual(self.policy.evaluate([reading(level)], self.config), [])

    def test_both_thresholds_are_independent(self):
        self.config["alerts"]["mouse"]["threshold"] = 30
        values = self.policy.evaluate([reading(25), reading(25, "keyboard")], self.config)
        self.assertEqual([r.key for r in values], ["mouse"])

    def test_disabled_and_charging_devices_do_not_alert(self):
        self.config["alerts"]["mouse"]["enabled"] = False
        self.assertEqual(self.policy.evaluate([reading(1)], self.config), [])
        self.assertEqual(self.policy.evaluate([reading(1, "keyboard", True)], self.config), [])

    def test_offline_and_error_do_not_alert(self):
        self.assertEqual(self.policy.evaluate([reading(None), reading(1, error="offline")], self.config), [])

    def test_recovery_hysteresis(self):
        self.policy.evaluate([reading(20)], self.config)
        for level in (21, 24, 25, 20):
            self.assertEqual(self.policy.evaluate([reading(level)], self.config), [])
        self.policy.evaluate([reading(26)], self.config)
        self.assertEqual(len(self.policy.evaluate([reading(20)], self.config)), 1)

    def test_charging_rearms_after_discharge(self):
        self.policy.evaluate([reading(10)], self.config)
        self.policy.evaluate([reading(12, charging=True)], self.config)
        self.assertEqual(len(self.policy.evaluate([reading(12)], self.config)), 1)

    def test_snooze_does_not_lose_pending_alert(self):
        self.policy.snoozed_until = 1800
        self.assertEqual(self.policy.evaluate([reading(10)], self.config, now=100), [])
        self.assertEqual(len(self.policy.evaluate([reading(10)], self.config, now=1801)), 1)

    def test_invalid_settings_are_sanitized(self):
        self.assertEqual(validate_config(None), defaults())
        self.assertEqual(validate_config({"alerts": []}), defaults())
        value = validate_config({"interval": 0, "dismiss_seconds": -1, "alerts": {
            "mouse": {"threshold": 200}, "keyboard": {"threshold": -5}}})
        self.assertEqual(value["interval"], 60)
        self.assertEqual(value["dismiss_seconds"], 12)
        self.assertEqual(value["alerts"]["mouse"]["threshold"], 99)
        self.assertEqual(value["alerts"]["keyboard"]["threshold"], 1)


class LastReadingTests(unittest.TestCase):
    def test_failed_read_keeps_previous_level_and_timestamp(self):
        previous = Reading("mouse", "雷柏 VT3S", "RAPOO VT3S", 50, False, updated=1000)
        failed = Reading("mouse", "雷柏 VT3S", "RAPOO VT3S", None, False, error="鼠标休眠或未连接")
        merged = merge_reading(previous, failed)
        self.assertEqual((merged.level, merged.updated, merged.error), (50, 1000, "鼠标休眠或未连接"))
        self.assertEqual(merge_reading(previous, reading(35)).level, 35)

    def test_saved_value_round_trips_and_bad_files_are_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "last.json"
            save_last(path, {"mouse": reading(50), "keyboard": Reading("keyboard", "k", "m", None)})
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(stored), {"mouse"})
            self.assertEqual(load_last(path)["mouse"].level, 50)
            self.assertEqual(load_last(Path(folder) / "missing.json"), {})
            for broken in ('[]', '{"mouse": {"level": 150}}', '{"mouse": {"level": "50"}}', 'nope'):
                path.write_text(broken, encoding="utf-8")
                self.assertEqual(load_last(path), {})


class RapooTests(unittest.TestCase):
    @staticmethod
    def packet(level=36, charging=False, mode=0x10):
        result = bytearray(19)
        result[0] = 0x07
        result[1] = mode
        result[2] = 3
        result[3], result[4] = 0x40, 0x06  # 1600 DPI
        result[5], result[6] = 0x40, 0x06
        result[7] = 0x02 if charging else 0x01
        result[8] = level
        result[17] = 7
        return bytes(result)

    def test_percentage_and_charge_flag(self):
        parsed = rapoo_proto.parse_status(self.packet(36))
        self.assertEqual((parsed.level, parsed.charging), (36, False))
        self.assertTrue(rapoo_proto.parse_status(self.packet(36, True)).charging)

    def test_full_and_empty_levels_are_kept(self):
        self.assertEqual(rapoo_proto.parse_status(self.packet(100)).level, 100)
        self.assertEqual(rapoo_proto.parse_status(self.packet(0)).level, 0)

    def test_alternate_mode_and_state_byte(self):
        self.assertEqual(rapoo_proto.parse_status(self.packet(50, mode=0x20)).level, 50)
        packet = bytearray(self.packet(50))
        packet[9] = 1
        self.assertTrue(rapoo_proto.parse_status(bytes(packet)).charging)

    def test_unrelated_or_invalid_frames_are_ignored(self):
        for packet in (bytearray(self.packet()[:8]), bytes(19)):
            self.assertIsNone(rapoo_proto.parse_status(packet))
        for index, value in ((0, 0x08), (1, 0x30), (2, 6)):
            broken = bytearray(self.packet())
            broken[index] = value
            self.assertIsNone(rapoo_proto.parse_status(bytes(broken)))
        broken = bytearray(self.packet())
        broken[3] = broken[4] = 0
        self.assertIsNone(rapoo_proto.parse_status(bytes(broken)))
        self.assertIsNone(rapoo_proto.parse_status(self.packet(101)))


class VgnTests(unittest.TestCase):
    @staticmethod
    def reply(level=84, state=0, report_id=0x04, command=0x1A):
        result = bytearray(64)
        result[0], result[3] = report_id, command
        result[8], result[9] = level, state
        return bytes(result)

    def test_percentage_and_charge_flag(self):
        parsed = vgn_proto.parse_reply(self.reply(84))
        self.assertEqual((parsed.level, parsed.charging), (84, False))
        for state in (1, 2):
            self.assertTrue(vgn_proto.parse_reply(self.reply(62, state)).charging)

    def test_request_matches_vendor_driver(self):
        packet = vgn_proto.build_request(64)
        self.assertEqual(len(packet), 64)
        self.assertEqual(packet[:8], bytes.fromhex("0400001a06000000"))

    def test_unrelated_or_invalid_replies_are_ignored(self):
        for reply in (self.reply(report_id=0x05), self.reply(command=0x1B), self.reply(101),
                      b"\x04\x00\x00\x1a", bytes(64)):
            self.assertIsNone(vgn_proto.parse_reply(reply))


if __name__ == "__main__":
    unittest.main()