import unittest
from pathlib import Path

from analyze_guided_capture import analyze
from guided_can_capture import canonical_frame


class CanonicalFrameTests(unittest.TestCase):
    def test_compact_frame_is_converted(self) -> None:
        self.assertEqual(
            canonical_frame("F,12345,1ca,4,05400000"),
            "t=12345us | ID 0x1CA | DLC 4 | DATA 05 40 00 00",
        )

    def test_malformed_dlc_is_rejected(self) -> None:
        self.assertIsNone(canonical_frame("F,12345,1CA,4,054000"))

    def test_legacy_frame_is_accepted(self) -> None:
        line = "t=9us | ID 0x1CA | DLC 4 | DATA 05 01 00 00"
        self.assertEqual(canonical_frame(line), line)


class GuidedAnalysisTests(unittest.TestCase):
    def test_known_button_and_page_hypotheses(self) -> None:
        session = Path(__file__).parent / "fixtures" / "synthetic_session"
        report = analyze(session)

        for label in (
            "scroll_up",
            "scroll_down",
            "page_forward",
            "page_backward",
            "volume_up",
            "volume_down",
            "phone_answer",
            "phone_end",
        ):
            self.assertTrue(
                report["button_mapping_0x1a8_byte_0"][label]["verified"]
            )
        page_messages = {
            finding["message"] for finding in report["known_0x1d0_page_messages"]
        }
        self.assertEqual(page_messages, {"audio_enter", "telephone_enter"})
        self.assertTrue(
            report["scroll_mapping_by_page"]["audio"]["scroll_up"]["verified"]
        )
        self.assertTrue(
            report["scroll_mapping_by_page"]["audio"]["scroll_down"]["verified"]
        )


if __name__ == "__main__":
    unittest.main()
