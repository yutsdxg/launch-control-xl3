"""Exercise the native map, assignment and snapshot paths together."""

import unittest
from unittest.mock import patch

import test_mixing as f
from test_configured_mixing import ObservableDevice, ObservableTrack, ObservableView
from test_initial_assignment_display import HardwareDisplay
from test_instrument_keyboard_navigation import surface_class
from test_shift_preview import NativeMappedControl

from Launch_Control_XL_3_Mixing.mixing_assignments import ConfiguredMixingAssignmentsComponent
from Launch_Control_XL_3_Mixing.preset_snapshots import PresetSnapshots


class Browser:
    def __init__(self):
        self.listeners = []
        self.hotswap_target = None

    def add_hotswap_target_listener(self, callback):
        self.listeners.append(callback)

    def remove_hotswap_target_listener(self, callback):
        self.listeners.remove(callback)

    def notify(self, target):
        self.hotswap_target = target
        for callback in tuple(self.listeners):
            callback()


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.device = ObservableDevice()
        self.p = self.device.parameters[1]
        self.p.value = 0.45
        self.track = ObservableTrack("Track", devices=(self.device,))
        self.other = ObservableTrack("Other", devices=(ObservableDevice(),))
        self.song = f.FakeSong((self.track, self.other))
        self.song.view = ObservableView(self.track)
        self.browser = Browser()
        self.store = PresetSnapshots(self.song, self.browser)
        self.addCleanup(self.store.disconnect)

    def test_enter_cancel_and_switch_targets_do_not_recapture_edited_values(self):
        self.p.value = 0.78
        for target in (self.device, None, self.device, self.other.devices[0], self.device):
            self.browser.notify(target)
            self.assertEqual(self.store.lookup(self.p), 0.45)
        # Same preset name, same wrapper, different values.
        self.p.value = 0.24
        self.browser.notify(self.device)
        self.p.value = 0.64
        self.browser.notify(None)
        self.store.poll()
        self.assertEqual(self.store.lookup(self.p), 0.24)

    def test_direct_load_changes_name_and_values_but_rename_or_edit_alone_does_not(self):
        self.p.value = 0.78
        self.store.poll()
        self.device.name = "Manual name"
        self.store.poll()
        self.assertEqual(self.store.lookup(self.p), 0.45)
        self.device.name = "New preset"
        self.p.value = 0.3
        self.device.parameters[2].value = 0.4
        self.store.poll()
        self.p.value = 0.1
        self.store.poll()
        self.assertEqual(self.store.lookup(self.p), 0.3)
        self.assertEqual(self.store.lookup(self.device.parameters[2]), 0.4)

    def test_unselected_devices_are_captured_on_open_and_insertion(self):
        old = self.other.devices[0]
        old.parameters[1].value = 0.9
        new = ObservableDevice()
        new.parameters[1].value = 0.22
        self.other.devices = (new, old)
        new.parameters[1].value = 0.8
        self.song.view.selected_track = self.other
        self.store.poll()
        self.assertEqual(self.store.lookup(new.parameters[1]), 0.22)
        self.assertEqual(self.store.lookup(old.parameters[1]), 0.0)
        self.other.devices = (old,)
        self.assertIsNone(self.store.lookup(new.parameters[1]))
        self.assertFalse(new.parameter_listeners)
        self.assertEqual(self.store.lookup(old.parameters[1]), 0.0)

    def test_replaced_parameters_and_disconnect(self):
        new = f.FakeParameter(self.p.name, 0.6)
        self.device.replace_parameters([new])
        self.assertIsNone(self.store.lookup(self.p))
        self.assertEqual(self.store.lookup(new), 0.6)
        self.store.disconnect()
        self.assertFalse(self.track.device_listeners)
        self.assertFalse(self.device.parameter_listeners)
        self.assertFalse(self.browser.listeners)
        self.assertFalse(self.song.view.listeners)

    def test_direct_load_just_after_selecting_track(self):
        device = self.other.devices[0]
        self.song.view.selected_track = self.other
        device.name = "New preset"
        device.parameters[1].value = 0.43
        self.store.poll()
        self.assertEqual(self.store.lookup(device.parameters[1]), 0.43)

    def test_exposing_more_macros_does_not_commit_edits(self):
        self.p.value = 0.9
        extra = f.FakeParameter(self.p.name, 0.7)
        self.device.replace_parameters([self.p, extra])
        self.assertEqual(self.store.lookup(self.p), 0.45)
        self.assertEqual(self.store.lookup(extra), 0.7)

    def test_return_track_and_send_added_after_open_and_track_removal(self):
        cue = self.song.master_track.mixer_device.cue_volume
        cue.value = 0.3
        ret = ObservableTrack("Return")
        ret.mixer_device.volume.value = 0.2
        self.song.return_tracks = (ret,)
        send = f.FakeParameter("Send C", 0.62)
        self.track.mixer_device.sends += (send,)
        self.song.tracks = (self.track,)
        self.store._refresh_tracks()
        self.assertEqual(self.store.lookup(send), 0.62)
        self.assertEqual(self.store.lookup(ret.mixer_device.volume), 0.2)
        self.assertEqual(self.store.lookup(cue), 0)
        self.assertFalse(self.other.device_listeners)
        self.assertIsNone(self.store.lookup(self.other.devices[0].parameters[1]))

    def test_max_for_live_layout_and_unsupported_replacement(self):
        device = ObservableDevice()
        device.class_name = "MxDeviceAudioEffect"
        device.name = "Ducker Snappy"
        names = ("Device On", "Depth", "Rate", "Hold", "Jitter", "Offset", "Phase",
                 "Re-Trigger", "Shape", "Smooth", "Steps", "Rate", "Time Mode", "WaveShape", "x10")
        device.replace_parameters([f.FakeParameter(n, i / 20) for i, n in enumerate(names)])
        self.track.devices = (device,)
        rate, sync_rate = device.parameters[2], device.parameters[11]
        self.assertEqual(self.store.lookup(rate), 0.1)
        self.assertEqual(self.store.lookup(sync_rate), 0.55)
        self.browser.notify(device)
        rate.value = 0.8
        self.browser.notify(device)
        self.assertEqual(self.store.lookup(rate), 0.8)
        device.replace_parameters([device.parameters[0], rate])
        self.assertIsNone(self.store.lookup(rate))


class SetLoadTest(unittest.TestCase):
    def setUp(self):
        self.device = ObservableDevice()
        self.wet = self.device.parameters[1]
        self.wet.value = 0.55
        self.other = ObservableDevice()
        self.track = ObservableTrack("Drum", devices=(self.device,))
        self.song = f.FakeSong((self.track, ObservableTrack("Other", devices=(self.other,))))
        self.mixing = ConfiguredMixingAssignmentsComponent(assignments={
            "fader_7": {"device": 1, "parameter": self.wet.name},
            "encoder_16": {"mixer": "pan"},
        })
        self.router = f.CONTROL_ROUTER.ControlRouterComponent()
        for component in (self.mixing, self.router):
            component.song = self.song
            self.addCleanup(component.disconnect)
        self.button = f.FakeButton(104)
        self.fader = NativeMappedControl(relative=False)
        self.pan = NativeMappedControl(relative=True)
        self.router.set_novation_button(self.button)
        self.router.set_fader_7(self.fader)
        self.router.set_encoder_16(self.pan)
        self.router.set_target_components(self.mixing)

    def rack(self, values):
        device = ObservableDevice()
        device.class_name = "AudioEffectGroupDevice"
        device.replace_parameters([device.parameters[0]] + [
            f.FakeParameter(name, value, maximum=127)
            for name, value in zip(("Balance", "Width", "HPF", "Volume"), values)
        ])
        return device

    def test_rack_with_placeholder_zeros_waits_for_restoration_on_set_open(self):
        rack = self.rack((0, 0, 0, 0))
        self.track.devices = (rack,)
        self.router._poll_snapshots()
        store = self.router._snapshots
        self.button.receive(127)
        self.assertIsNone(store.lookup(rack.parameters[1]))
        self.button.receive(0)
        loaded = (63.5, 63.5, 0, 62.05138)
        for p, value in zip(rack.parameters[1:], loaded):
            p.value = value
        self.router._poll_snapshots()
        for p in rack.parameters[1:]:
            p.value = 97
        self.router._poll_snapshots()
        self.assertEqual(tuple(map(store.lookup, rack.parameters[1:])), loaded)

    def test_added_track_rack_waits_through_selection_and_parameter_notifications(self):
        self.router._poll_snapshots()
        store = self.router._snapshots
        rack = self.rack((0, 0, 0, 0))
        added = ObservableTrack("Audio", devices=(rack,))
        self.song.tracks += (added,)
        store._refresh_tracks()
        self.song.view.selected_track = added
        store.poll()
        rack.replace_parameters(rack.parameters)
        self.assertIsNone(store.lookup(rack.parameters[1]))
        rack.parameters[1].value = 41
        self.song.view.selected_track = self.track
        self.router._poll_snapshots()
        self.assertEqual(store.lookup(rack.parameters[1]), 41)

    def test_rack_with_saved_zeros_is_captured_once_and_removal_cancels_pending_load(self):
        rack = self.rack((0, 0, 0, 0))
        self.track.devices = (rack,)
        self.router._poll_snapshots()
        removed = self.rack((0, 0, 0, 0))
        self.track.devices = (rack, removed)
        self.track.devices = (rack,)
        self.router._poll_snapshots()
        rack.parameters[1].value = 27
        self.router._poll_snapshots()
        self.assertEqual(self.router._snapshots.lookup(rack.parameters[1]), 0)
        self.assertFalse(removed.parameter_listeners)
        self.assertIsNone(self.router._snapshots.lookup(removed.parameters[1]))

    def test_loaded_rack_with_nonzero_values_keeps_first_tick_even_after_edit(self):
        rack = self.rack((48, 0, 0, 0))
        self.track.devices = (rack,)
        self.router._poll_snapshots()
        rack.parameters[1].value = 91
        self.router._poll_snapshots()
        self.assertEqual(self.router._snapshots.lookup(rack.parameters[1]), 48)

    def test_first_tick_captures_restored_set_including_unselected_tracks_and_mixer(self):
        self.assertIsNone(self.router._snapshots)
        self.wet.value = 0.0
        self.other.parameters[1].value = 0.23
        self.track.mixer_device.panning.value = -0.4
        self.router._poll_snapshots()
        self.wet.value = self.other.parameters[1].value = 0.7
        self.track.mixer_device.panning.value = 0.1
        self.router._poll_snapshots()
        self.router.set_target_components(self.mixing)
        self.button.receive(127)
        self.fader.receive(90)
        self.pan.receive(65)
        self.assertEqual(self.wet.value, 0.0)
        self.assertEqual(self.track.mixer_device.panning.value, -0.4)
        self.assertEqual(self.router._snapshots.lookup(self.other.parameters[1]), 0.23)

    def test_early_press_neither_captures_defaults_nor_replays_input(self):
        self.button.receive(127)
        self.fader.receive(90)
        self.assertIsNone(self.router._snapshots)
        self.assertEqual(self.wet.value, 0.55)
        self.wet.value = 0.23
        self.router._poll_snapshots()
        self.assertEqual(self.wet.value, 0.23)
        self.wet.value = 0.8
        self.fader.receive(91)
        self.assertEqual(self.wet.value, 0.8)
        self.track.mixer_device.panning.value = 0.4
        self.pan.receive(65)
        self.assertEqual(self.track.mixer_device.panning.value, 0)
        self.button.receive(0)
        self.button.receive(127)
        self.fader.receive(96)
        self.assertEqual(self.wet.value, 0.23)

    def test_press_after_direct_preset_load_still_observes_latest_values(self):
        self.router._poll_snapshots()
        self.device.name = "New preset"
        self.wet.value = 0.36
        self.button.receive(127)
        self.wet.value = 0.8
        self.fader.receive(90)
        self.assertEqual(self.wet.value, 0.36)


class ResetControlTest(unittest.TestCase):
    def setUp(self):
        self.device = ObservableDevice()
        self.knob, self.slider = self.device.parameters[1:3]
        self.knob.value, self.slider.value = 0.45, 0.12
        self.instrument = f.FakeInstrumentDevice()
        self.track = ObservableTrack("Selected", devices=(self.device, f.FakeDevice(2), self.instrument))
        self.song = f.FakeSong((self.track,))
        self.mixing = ConfiguredMixingAssignmentsComponent(assignments={
            "encoder_1": {"device": 1, "parameter": self.knob.name},
            "fader_1": {"device": 1, "parameter": self.slider.name},
            "fader_2": {"device": 1, "parameter": self.slider.name, "min": 0.2, "max": 0.8,
                        "takeover": "pickup", "auto_bypass": {"off_at": "min"}},
            "encoder_2": {"device": 1, "parameter": "Device On", "directional_on_off": True},
            "encoder_24": {"mixer": "pan"},
        })
        self.inst = f.INSTRUMENT_ASSIGNMENTS.InstrumentAssignmentsComponent()
        self.router = f.CONTROL_ROUTER.ControlRouterComponent()
        for component in (self.mixing, self.inst, self.router):
            component.song = self.song
            self.addCleanup(component.disconnect)
        self.button, self.shift, self.touch = f.FakeButton(104), f.FakeButton(63), f.FakeButton()
        self.router.set_novation_button(self.button)
        self.router.set_shift_button(self.shift)
        self.router.set_encoder_1_touch(self.touch)
        self.router.set_target_components(self.mixing, self.inst)
        self.router._poll_snapshots()
        self.encoder, self.display = self.bind("encoder_1")
        self.fader, _ = self.bind("fader_1")
        self.knob.value = self.slider.value = 0.8

    def bind(self, name):
        control = NativeMappedControl(relative=name.startswith("encoder_"))
        display = HardwareDisplay()
        getattr(self.router, "set_" + name)(control)
        getattr(self.router, "set_" + name + "_display")(display)
        return control, display

    def test_button_alone_neutral_and_touch_are_inert(self):
        self.assertEqual(f.MAPPINGS.create_mappings(None)["Control_Router"]["novation_button"],
                         "novation_button")
        self.button.receive(127)
        self.touch.receive(127)
        self.encoder.receive(64)
        self.touch.receive(0)
        self.assertEqual(self.display.popup_count, 0)
        self.assertEqual(self.knob.value, 0.8)
        self.button.receive(0)
        self.assertEqual(self.slider.value, 0.8)
        self.assertIs(self.encoder.mapped_parameter, self.knob)

    def test_each_control_once_and_native_mapping_resumes_only_after_release(self):
        self.button.receive(127)
        self.mixing._update_assignments(force=True)
        self.encoder.receive(63)
        self.assertEqual(self.knob.value, 0.45)
        self.assertEqual(self.display.fields[2], "RESET 0.45")
        self.assertEqual(self.slider.value, 0.8)
        self.knob.value = 0.71
        self.button.receive(127)
        self.encoder.receive(65)
        self.assertEqual(self.knob.value, 0.71)
        self.fader.receive(64)
        self.fader.receive(127)
        self.assertEqual(self.slider.value, 0.12)
        self.assertFalse(self.encoder.native_updates or self.fader.native_updates)
        self.button.receive(0)
        self.assertEqual(self.slider.value, 0.12)
        self.fader.receive(127)
        self.assertEqual(self.slider.value, 1)
        self.button.receive(127)
        self.encoder.receive(65)
        self.assertEqual(self.knob.value, 0.45)

    def test_preview_and_lock_override_reset_in_both_release_orders(self):
        self.shift.receive(127)
        self.button.receive(127)
        self.encoder.receive(65)
        self.assertEqual(self.knob.value, 0.8)
        self.shift.receive(0)
        self.router.set_locked(True)
        self.fader.receive(127)
        self.assertEqual(self.slider.value, 0.8)
        self.router.set_locked(False)
        self.assertIsNone(self.fader.mapped_parameter)
        self.fader.receive(0)
        self.assertEqual(self.slider.value, 0.12)
        self.shift.receive(127)
        self.button.receive(0)
        self.assertIsNone(self.encoder.mapped_parameter)
        self.shift.receive(0)
        self.assertIs(self.encoder.mapped_parameter, self.knob)

    def test_mode_change_preserves_gesture_and_does_not_send_navigation(self):
        nav, _ = self.bind("encoder_24")
        self.button.receive(127)
        self.encoder.receive(65)
        self.mixing.set_active(False)
        self.inst.set_active(True)
        self.instrument.parameters[1].value = self.instrument.parameters[25].value = 0.7
        self.encoder.receive(63)
        self.assertEqual(self.instrument.parameters[1].value, 0.7)
        with patch.object(self.inst._keyboard_navigation, "receive_value") as press:
            nav.receive(65)
            press.assert_not_called()
        self.fader.receive(127)
        self.assertEqual(self.instrument.parameters[25].value, 0)
        self.button.receive(0)
        self.button.receive(127)
        self.encoder.receive(65)
        self.assertEqual(self.instrument.parameters[1].value, 0)

    def test_missing_disabled_and_plugin_parameters_do_not_fall_back_to_default(self):
        self.knob.is_enabled = False
        self.button.receive(127)
        self.encoder.receive(65)
        self.assertEqual(self.knob.value, 0.8)
        self.assertEqual(self.display.fields[2], "Disabled")
        self.button.receive(0)
        plugin = ObservableDevice()
        plugin.class_name = "PluginDevice"
        plugin.parameters[1].value = 0.7
        self.track.devices = (plugin,)
        self.button.receive(127)
        self.encoder.receive(63)
        self.assertEqual(plugin.parameters[1].value, 0.7)
        self.assertEqual(self.display.fields[2], "No Snapshot")
        self.track.devices = ()
        self.fader.receive(127)
        self.assertFalse(self.fader.native_updates)

    def test_bounded_fader_restores_raw_value_without_bypass_then_restarts_pickup(self):
        bounded, _ = self.bind("fader_2")
        self.button.receive(127)
        bounded.receive(0)
        self.assertEqual(self.slider.value, 0.12)
        self.assertEqual(self.device.parameters[0].value, 1)
        self.button.receive(0)
        self.assertEqual(self.slider.value, 0.12)
        # First normal input clamps an out-of-range preset to the nearest
        # boundary. It must not replay the physical position of the fader.
        bounded.receive(127)
        self.assertEqual(self.slider.value, 0.2)

    def test_unassignable_quantized_range_does_not_reset(self):
        self.slider.is_quantized = True
        self.slider.value = 1
        bounded, display = self.bind("fader_2")
        self.button.receive(127)
        bounded.receive(0)
        self.assertEqual(self.slider.value, 1)
        self.assertEqual(display.fields[1], "Unassigned")

    def test_acceleration_does_not_apply_a_delta_after_reset(self):
        with patch.object(f.INSTRUMENT_ASSIGNMENTS, "encoder_acceleration_enabled", return_value=True):
            self.mixing.set_active(False)
            self.inst.set_active(True)
            parameter = self.instrument.parameters[1]
            parameter.value = 0.6
            self.button.receive(127)
            self.encoder.receive(127)
            self.encoder.receive(96)
            self.button.receive(0)
            self.assertEqual(parameter.value, 0)
            self.encoder.receive(65)
            self.assertGreater(parameter.value, 0)

    def test_legacy_guard_and_on_off(self):
        legacy = f.FIXED_ASSIGNMENTS.FixedAssignmentsComponent()
        legacy.song = self.song
        self.addCleanup(legacy.disconnect)
        self.mixing.set_active(False)
        self.router.set_target_components(legacy, self.inst)
        switch, _ = self.bind("encoder_2")
        self.device.parameters[0].value = 0
        self.button.receive(127)
        self.encoder.receive(65)
        self.assertEqual(legacy._loopcloud_metric_submode, "loopcloud")
        switch.receive(63)
        self.assertEqual(self.device.parameters[0].value, 1)

    def test_change_track_before_timer_uses_current_track_and_snapshot(self):
        other = ObservableDevice()
        other.parameters[1].value = 0.55
        track = ObservableTrack("Other", devices=(other,))
        self.song.tracks += (track,)
        self.router._snapshots._refresh_tracks()
        other.parameters[1].value = 0.15
        self.button.receive(127)
        self.song.view.selected_track = track
        self.encoder.receive(63)
        self.assertEqual(other.parameters[1].value, 0.55)
        self.assertEqual(self.knob.value, 0.8)

    def test_mixer_and_directional_device_on_and_button_replacement(self):
        pan, _ = self.bind("encoder_24")
        toggle, _ = self.bind("encoder_2")
        self.device.parameters[0].value = 0
        self.track.mixer_device.panning.value = 0.7
        self.button.receive(127)
        toggle.receive(63)
        pan.receive(65)
        self.assertEqual(self.device.parameters[0].value, 1)
        self.assertEqual(self.track.mixer_device.panning.value, 0)
        self.router.set_novation_button(f.FakeButton())
        self.assertFalse(self.button.listeners)
        self.assertIs(self.fader.mapped_parameter, self.slider)

    def test_change_set_discards_values_and_cancels_press(self):
        self.button.receive(127)
        other = ObservableDevice()
        other.parameters[1].value = 0.39
        song = f.FakeSong((ObservableTrack("New Set", devices=(other,)),))
        for component in (self.mixing, self.inst, self.router):
            component.song = song
        self.router._poll_snapshots()
        self.assertIsNone(self.router._reset_gesture)
        self.assertIsNone(self.router._snapshots.lookup(self.knob))
        other.parameters[1].value = 0.95
        self.button.receive(127)
        self.encoder.receive(65)
        self.assertEqual(other.parameters[1].value, 0.39)

    def test_lost_button_release_on_port_change(self):
        surface_type = surface_class()
        surface = surface_type.__new__(surface_type)
        surface.component_map = {"Control_Router": self.router}
        surface.sent_midi = []
        surface.port_changes = 0
        self.button.receive(127)
        surface.port_settings_changed()
        self.assertIs(self.fader.mapped_parameter, self.slider)
        self.assertEqual(self.slider.value, 0.8)
        self.fader.receive(0)
        self.assertEqual(self.slider.value, 0)
