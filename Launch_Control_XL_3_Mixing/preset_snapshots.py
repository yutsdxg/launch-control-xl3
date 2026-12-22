"""Per-set reset values. Match Live objects, never track positions or preset names."""

from math import isfinite

from ableton.v3.live import liveobj_valid

from .mixing_targets import LiveListener
from .track_resolver import selected_track


LIVE_ERRORS = (AttributeError, RuntimeError, TypeError, ValueError)

# Max exposes a generic class name even when changing device types in place.
# Match the number of controls (excluding Device On) and distinctive short
# names from Live 12's Core Library / Granulator III, independent of ordering.
MAX_LAYOUTS = {
    "MxDeviceAudioEffect": (
        (14, {"Depth", "Rate", "Hold", "Jitter", "Phase", "WaveShape", "x10"}),  # LFO
        (14, {"Depth", "Rate", "GridSize", "Jitter", "Manual", "Trigger", "Snap"}),  # Shaper
        (6, {"Delay", "Fall", "Gain", "Rise", "Delay Mode"}),  # Envelope Follower
    ),
    "MxDeviceMidiEffect": (
        (15, {"Echo Time", "Env Feedback", "ASlope", "DSlope", "SustainMode"}),  # Envelope MIDI
        (24, {"Pitch Curve", "Press Curve", "Slide Curve", "Pitch Link", "Slide Link"}),  # MPE Control
        (29, {"Pitch Curve", "Press Curve", "Slide Curve", "Note PB On", "Press Default"}),  # MPE to MIDI
        (8, {"Beat Division", "Delay Mode", "Feed Delay", "Ms Delay", "Thru/Mute"}),  # Note Echo
    ),
    "MxDeviceInstrument": (
        (115, {"Capture", "Density", "Detune", "Env 2 > Grain", "Vol Var", "LFO Beat"}),  # Granulator III
    ),
}


def _same(a, b):
    try:
        return liveobj_valid(a) and a == b
    except LIVE_ERRORS:
        return False


def _supported(device, parameters):
    kind = device.class_name
    if kind.startswith("MxDevice"):
        names = {p.name for p in parameters}
        return any(len(parameters) == size + 1 and required <= names
                   for size, required in MAX_LAYOUTS.get(kind, ()))
    return bool(kind) and "plugin" not in kind.lower()


def _value(parameter):
    try:
        value = parameter.value
        if isfinite(value):
            return value
    except LIVE_ERRORS:
        pass
    return None


class _Device:
    def __init__(self, device, pending_racks):
        self.device = device
        self._pending_racks = pending_racks
        self.params = self.values = self.last = ()
        self.name = None
        self.listener = LiveListener(device, "parameters", self._on_parameters)
        self.capture()
        # Live can publish the Rack and its macro names before restoring
        # their values. Ignore Device On and allow one tick even for a
        # genuinely all-zero preset, then accept zeros like any other value.
        if device.class_name == "AudioEffectGroupDevice" and not any(self.values[1:]):
            self.params = self.values = self.last = ()
            pending_racks.add(self)

    def _on_parameters(self, *unused):
        # Exposing another Rack macro should not commit edits to the others.
        old_params, old_values, old_name = self.params, self.values, self.name
        self.capture()
        if self.name == old_name and old_params and self.params:
            self.values = tuple(next((v for p, v in zip(old_params, old_values) if _same(p, param)), value)
                                for param, value in zip(self.params, self.values))

    def capture(self):
        if self in self._pending_racks:
            return
        # Never reuse a previous device's values after an incomplete load.
        self.params = self.values = self.last = ()
        try:
            self.name = self.device.name
            params = tuple(self.device.parameters)
            if _supported(self.device, params):
                self.params = params
                self.values = self.last = tuple(map(_value, params))
        except LIVE_ERRORS:
            pass

    def observe(self, continuous):
        # Direct browser loads have no hotswap notification. A rename alone
        # must not save edits made since the original preset was loaded.
        if not self.params:
            return
        try:
            name = self.device.name
            current = tuple(map(_value, self.params))
            if continuous and name != self.name and current != self.last:
                self.capture()
            else:
                self.name, self.last = name, current
        except LIVE_ERRORS:
            pass

    def disconnect(self):
        self._pending_racks.discard(self)
        self.listener.disconnect()


def _reconcile(previous, objects, factory, attr):
    """Retain snapshots through inserts, reordering and wrapper changes."""
    remaining = list(previous)
    result = []
    for obj in objects:
        match = next((s for s in remaining if _same(getattr(s, attr), obj)), None)
        if match is None:
            match = factory(obj)
        else:
            remaining.remove(match)
        result.append(match)
    for state in remaining:
        state.disconnect()
    return result


class _Track:
    def __init__(self, track, pending_racks):
        self.track = track
        self._pending_racks = pending_racks
        self.devices = []
        self.mixer = []
        self.listener = LiveListener(track, "devices", self.refresh)
        self.refresh()

    def refresh(self, *unused):
        try:
            devices = [d for d in self.track.devices if "plugin" not in d.class_name.lower()]
            self.devices = _reconcile(self.devices, devices, lambda d: _Device(d, self._pending_racks), "device")
        except LIVE_ERRORS:
            pass

    def refresh_mixer(self, master):
        try:
            mixer = self.track.mixer_device
            params = [mixer.volume, mixer.panning]
            if _same(self.track, master):
                params.append(mixer.cue_volume)
            else:
                params.extend(mixer.sends)
            updated = []
            for param in params:
                if liveobj_valid(param):
                    old = next((pair for pair in self.mixer if _same(pair[0], param)), None)
                    updated.append(old if old is not None else (param, _value(param)))
            self.mixer = updated
        except LIVE_ERRORS:
            pass

    def disconnect(self):
        self.listener.disconnect()
        for state in self.devices:
            state.disconnect()


class PresetSnapshots:
    def __init__(self, song, browser):
        self.song = song
        self.browser = browser
        self.tracks = []
        self._pending_racks = set()
        self._selected = selected_track(song)
        self._target = None
        self.listeners = [LiveListener(song, event, self._refresh_tracks)
                          for event in ("tracks", "return_tracks")]
        self.listeners.append(LiveListener(song.view, "selected_track", self.poll))
        if browser is not None:
            self.listeners.append(LiveListener(browser, "hotswap_target", self._on_hotswap))
        self._refresh_tracks()

    def _refresh_tracks(self, *unused):
        try:
            tracks = (*self.song.tracks, *getattr(self.song, "return_tracks", ()), self.song.master_track)
            self.tracks = _reconcile(self.tracks, tracks, lambda t: _Track(t, self._pending_racks), "track")
            for track in self.tracks:
                track.refresh_mixer(self.song.master_track)
        except LIVE_ERRORS:
            pass

    def _device(self, device):
        return next((state for track in self.tracks for state in track.devices
                     if _same(state.device, device)), None)

    def _on_hotswap(self, *unused):
        try:
            target = self.browser.hotswap_target
        except LIVE_ERRORS:
            self._target = None
            return
        previous, self._target = self._target, target
        # Entering and cancelling emit notifications too. Only the repeated
        # target signals a load in the tested Live 12.4 browser.
        if _same(previous, target):
            state = self._device(target)
            if state is not None:
                state.capture()

    def capture_pending_racks(self):
        # Only the periodic task may finish a load, never selection or input.
        while self._pending_racks:
            self._pending_racks.pop().capture()

    def poll(self, *unused):
        track = selected_track(self.song)
        continuous = _same(self._selected, track)
        self._selected = track
        for state in self.tracks:
            if _same(state.track, track):
                for device in state.devices:
                    device.observe(continuous)
                break

    def lookup(self, parameter):
        parent = getattr(parameter, "canonical_parent", None)
        state = self._device(parent)
        if state is not None:
            return next((v for p, v in zip(state.params, state.values) if _same(p, parameter)), None)
        return next((v for track in self.tracks for p, v in track.mixer if _same(p, parameter)), None)

    def disconnect(self):
        for listener in self.listeners:
            listener.disconnect()
        for track in self.tracks:
            track.disconnect()
        self.tracks.clear()
        self.listeners.clear()
        self._target = self._selected = None
