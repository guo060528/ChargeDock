import unittest

from rapoo_config import (ConfigError, POLL_CODES, decode_polling, encode_polling,
                          pack_stages, unpack_stages)


class PollingTests(unittest.TestCase):
    def test_known_codes_round_trip(self):
        for hz, code in POLL_CODES.items():
            self.assertEqual(encode_polling(hz), code)
            self.assertEqual(decode_polling(code), hz)

    def test_unknown_values_are_rejected(self):
        self.assertIsNone(decode_polling(0x00))
        for hz in (0, 100, 3000, None, "abc"):
            with self.assertRaises(ConfigError):
                encode_polling(hz)


class StageTests(unittest.TestCase):
    def test_stages_pack_as_little_endian_pairs(self):
        data = pack_stages([400, 1600, 6400])
        self.assertEqual(data, bytes((0x90, 0x01, 0x40, 0x06, 0x00, 0x19)))
        self.assertEqual(unpack_stages(data, 3), [400, 1600, 6400])

    def test_out_of_range_dpi_is_rejected(self):
        for value in (0, 49, 65536, -100):
            with self.assertRaises(ConfigError):
                pack_stages([value])


if __name__ == "__main__":
    unittest.main()
