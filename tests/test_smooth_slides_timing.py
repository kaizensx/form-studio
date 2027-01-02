"""The slide observer and frame timer use one clock, including on a slow event loop."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).parent / "journeys"), *sys.path]):
    import smooth_slides


class Signal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback):
        self.callbacks.append(callback)

    def disconnect(self, callback):
        self.callbacks.remove(callback)

    def emit(self):
        for callback in list(self.callbacks):
            callback()


class Machine:
    def __init__(self, draw=True):
        self.slow = 1.0
        self.now = 10.0
        self.draw = draw
        self.win = type("Window", (), {"afterAnimating": Signal()})()

    def _pump(self, ms):
        # A busy runner can take much longer than the requested 120 ms lead.
        self.now += (500 if ms == 120 else ms) / 1000
        if self.draw:
            self.win.afterAnimating.emit()

    def check(self, condition, message):
        if not condition:
            raise AssertionError(message)


class SlideTiming(unittest.TestCase):
    def test_lead_is_excluded_from_both_observer_and_frame_timer(self):
        ui = Machine()
        starts, observations = [], []

        def observe():
            if starts:
                observations.append((ui.now - starts[0]) * 1000)

        def press():
            ui.now += 0.020
            ui.win.afterAnimating.emit()

        ui.win.afterAnimating.connect(observe)
        with patch.dict("os.environ", {"FORM_SLIDES_LEAD": "120"}), \
                patch.object(smooth_slides.time, "perf_counter", lambda: ui.now):
            result = smooth_slides.measure(ui, press, 40, started=starts.append)
        self.assertAlmostEqual(starts[0], 10.5)
        self.assertAlmostEqual(observations[0], 20)
        self.assertEqual(result["lead"], 500)
        self.assertEqual(result["first"], 20)
        self.assertEqual(ui.win.afterAnimating.callbacks, [observe])

    def test_no_frames_cannot_pass_a_timing_assertion(self):
        ui = Machine(draw=False)
        with patch.object(smooth_slides.time, "perf_counter", lambda: ui.now), \
                self.assertRaisesRegex(AssertionError, "no frames observed"):
            smooth_slides.measure(ui, lambda: None, 40)
        self.assertEqual(ui.win.afterAnimating.callbacks, [])

    def test_incomplete_transition_is_not_a_valid_measurement(self):
        ui = Machine()
        with patch.object(smooth_slides.time, "perf_counter", lambda: ui.now), \
                self.assertRaisesRegex(AssertionError, "did not finish"):
            smooth_slides.measure(ui, lambda: None, 10, done=lambda: False, timeout=0.1)
        self.assertEqual(ui.win.afterAnimating.callbacks, [])


if __name__ == "__main__":
    unittest.main()
