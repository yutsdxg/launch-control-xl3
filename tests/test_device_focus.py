import types
import unittest

import test_mixing as fixtures
from test_shift_preview import NativeMappedControl

from Launch_Control_XL_3_Mixing.device_focus import DEVICE_CHAIN_VIEW, GESTURE_GAP, DeviceFocus
from Launch_Control_XL_3_Mixing.mixing_assignments import ConfiguredMixingAssignmentsComponent


class ApplicationView:
    def __init__(self, events):
        self.visible = False
        self.events = events

    def is_view_visible(self, view):
        return self.visible and view == DEVICE_CHAIN_VIEW

    def show_view(self, view):
        self.events.append(("show", view))
        self.visible = True


class DeviceFocusTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.application_view = ApplicationView(self.events)
        self.now = 0.0
        self.expand_on_select = False
        self.effect, self.reverb = fixtures.FakeDevice(1), fixtures.FakeDevice(2)
        self.instrument = fixtures.FakeInstrumentDevice()
        self.track = fixtures.FakeTrack("Current", devices=(self.effect, self.reverb, self.instrument))
        self.track.view = types.SimpleNamespace(selected_device=None)
        for device in self.track.devices:
            device.canonical_parent = self.track
            device.view = types.SimpleNamespace(is_collapsed=False)
        self.song = fixtures.FakeSong((self.track,))
        self.song.view.select_device = self.select_device
        self.mixer = ConfiguredMixingAssignmentsComponent(assignments={
            "encoder_1": {"device": 1, "parameter": "D1 P1"},
            "fader_1": {"device": 2, "parameter": "D2 P1", "min": 0.2, "max": 0.8, "takeover": "pickup"},
            "fader_2": {"mixer": "volume"},
        })
        self.instruments = fixtures.INSTRUMENT_ASSIGNMENTS.InstrumentAssignmentsComponent()
        for component in (self.mixer, self.instruments):
            component.song = self.song
            component._device_focus = DeviceFocus(self.application_view, clock=lambda: self.now)
            self.addCleanup(component.disconnect)
        self.router = fixtures.CONTROL_ROUTER.ControlRouterComponent()
        self.addCleanup(self.router.disconnect)
        self.router.song = self.song
        self.router.set_target_components(fixed_assignments=self.mixer, instrument_assignments=self.instruments)
        self.encoder = NativeMappedControl()
        self.fader = NativeMappedControl(relative=False)
        self.shift = fixtures.FakeButton()
        self.novation = fixtures.FakeButton(104)
        self.touch = fixtures.FakeButton()
        self.router.set_encoder_1(self.encoder)
        self.router.set_fader_1(self.fader)
        self.router.set_shift_button(self.shift)
        self.router.set_novation_button(self.novation)
        self.router.set_encoder_1_touch(self.touch)

    def test_reset_selects_each_device_once_and_preserves_collapsed_state(self):
        self.router._poll_snapshots()
        self.reverb.view.is_collapsed = True
        self.expand_on_select = True
        self.effect.parameters[1].value = self.reverb.parameters[1].value = 0.8
        self.novation.receive(127)
        self.touch.receive(127)
        self.encoder.receive(64)
        self.assertEqual(self.events, [])
        self.encoder.receive(63)
        self.fader.receive(90)
        self.now += GESTURE_GAP + 1
        self.encoder.receive(65)
        self.fader.receive(91)
        self.novation.receive(0)
        self.assertEqual(self.events, [
            ("show", DEVICE_CHAIN_VIEW), ("select", self.effect, False), ("select", self.reverb, False)])
        self.assertTrue(self.reverb.view.is_collapsed)
        self.assertEqual(self.effect.parameters[1].value, 0)
        self.assertEqual(self.reverb.parameters[1].value, 0)

    def test_instrument_reset_shows_hidden_view_even_at_baseline(self):
        self.router._poll_snapshots()
        self.mixer.set_active(False)
        self.instruments.set_active(True)
        self.instrument.parameters[25].value = 0.8
        self.novation.receive(127)
        self.encoder.receive(65)
        self.application_view.visible = False
        self.fader.receive(0)
        self.assertEqual(self.events, [("show", DEVICE_CHAIN_VIEW), ("select", self.instrument, False)] * 2)
        self.assertEqual(self.instrument.parameters[25].value, 0)

    def test_reset_reveals_assigned_plugin_without_writing(self):
        self.effect.class_name = "PluginDevice"
        self.router._poll_snapshots()
        self.effect.parameters[1].value = 0.65
        self.novation.receive(127)
        self.encoder.receive(65)
        self.assertEqual(self.events, [("show", DEVICE_CHAIN_VIEW), ("select", self.effect, False)])
        self.assertEqual(self.effect.parameters[1].value, 0.65)

    def test_reset_leaves_view_alone_for_mixer_unassigned_lock_and_keyboard(self):
        volume = NativeMappedControl(relative=False)
        unused, nav = NativeMappedControl(), NativeMappedControl()
        self.router.set_fader_2(volume)
        self.router.set_encoder_2(unused)
        self.router.set_encoder_24(nav)
        self.router._poll_snapshots()
        self.novation.receive(127)
        volume.receive(0)
        unused.receive(65)
        self.router.set_locked(True)
        self.encoder.receive(65)
        self.router.set_locked(False)
        self.mixer.set_active(False)
        self.instruments.set_active(True)
        nav.receive(63)
        self.assertEqual(self.events, [])

    def select_device(self, device, appoint):
        self.events.append(("select", device, appoint))
        self.track.view.selected_device = device
        if self.expand_on_select:
            device.view.is_collapsed = False

    def test_mixer_uses_first_input_even_while_pickup_is_waiting(self):
        self.reverb.view.is_collapsed = True
        self.expand_on_select = True
        parameter = self.reverb.parameters[1]
        parameter.value = 0.5
        volume = NativeMappedControl(relative=False)
        self.router.set_fader_2(volume)
        self.mixer._update_assignments()
        self.encoder.receive(64)
        volume.receive(100)
        self.assertEqual(self.events, [])

        self.fader.receive(0)
        self.assertEqual(self.events, [("show", DEVICE_CHAIN_VIEW), ("select", self.reverb, False)])
        self.assertTrue(self.reverb.view.is_collapsed)
        self.assertEqual(parameter.value, 0.5)
        self.encoder.receive(65)
        self.assertEqual(self.events[-1], ("select", self.effect, False))

    def test_repeat_input_is_coalesced_but_new_movements_and_hidden_view_reselect(self):
        self.encoder.receive(65)
        self.now += GESTURE_GAP / 2
        self.encoder.receive(65)
        self.assertEqual(len(self.events), 2)
        self.now += GESTURE_GAP
        self.encoder.receive(65)
        self.assertEqual(self.events[2:], [("select", self.effect, False)])

        self.application_view.visible = False
        self.encoder.receive(65)
        self.assertEqual(self.events[3:], [("show", DEVICE_CHAIN_VIEW), ("select", self.effect, False)])

    def test_shift_touch_and_fader_focus_without_value_changes(self):
        for mixer_mode, encoder_device, fader_device, fader_index in (
            (True, self.effect, self.reverb, 1),
            (False, self.instrument, self.instrument, 25),
        ):
            with self.subTest(mixer_mode=mixer_mode):
                self.mixer.set_active(mixer_mode)
                self.instruments.set_active(not mixer_mode)
                self.shift.receive(127)
                self.assertEqual(self.events, [])
                encoder_parameter = encoder_device.parameters[1]
                fader_parameter = fader_device.parameters[fader_index]
                self.touch.receive(127)
                self.assertEqual(self.events[-1], ("select", encoder_device, False))
                self.now += GESTURE_GAP + 0.01
                self.fader.receive(95)
                self.assertEqual(self.events[-1], ("select", fader_device, False))
                self.assertEqual(len(self.events), 3)
                self.assertEqual((encoder_parameter.value, fader_parameter.value), (0.0, 0.0))
                self.assertEqual((self.encoder.native_updates, self.fader.native_updates), ([], []))
                self.shift.receive(0)
                self.events.clear()
                self.application_view.visible = False

    def test_instrument_parameter_button_still_operates_in_shift(self):
        self.mixer.set_active(False)
        self.instruments.set_active(True)
        parameter_button = fixtures.FakeButton()
        self.router.set_track_button_1(parameter_button)
        self.shift.receive(127)
        parameter_button.receive(0)
        self.assertEqual(self.events, [])

        parameter_button.receive(127)
        self.assertEqual(self.track.view.selected_device, self.instrument)
        self.assertEqual(self.instrument.parameters[33].value, 1.0)
        self.router.set_locked(True)
        self.events.clear()
        self.touch.receive(127)
        parameter_button.receive(127)
        self.assertEqual(self.events, [])
        self.assertEqual(self.instrument.parameters[33].value, 1.0)

    def test_consumed_input_routes_to_active_assignment_without_replaying_value(self):
        for mixer_mode, expected_device in ((True, self.effect), (False, self.instrument)):
            with self.subTest(mixer_mode=mixer_mode):
                self.mixer.set_active(mixer_mode)
                self.instruments.set_active(not mixer_mode)
                self.router._on_consumed_encoder_input("encoder_1", 65)
                self.assertEqual(self.events[-1], ("select", expected_device, False))
                self.assertEqual(expected_device.parameters[1].value, 0.0)
