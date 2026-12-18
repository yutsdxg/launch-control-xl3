"""Read-only Live preset probe. Use a spare control surface with both ports None."""

import json
import logging
import time

import Live
from ableton.v2.base import task
from ableton.v2.control_surface import ControlSurface
from ableton.v3.live import liveobj_valid


LOGGER = logging.getLogger(__name__)
TRACK_NAME = "LCXL3 Probe"
LIVE_ERRORS = (AttributeError, RuntimeError, TypeError)


def create_instance(c_instance):
    return PresetProbe(c_instance=c_instance)


def _same(previous, current):
    try:
        return liveobj_valid(previous) and previous == current
    except LIVE_ERRORS:
        return False


class PresetProbe(ControlSurface):
    def __init__(self, *args, **kwargs):
        self._track = None
        self._previous = {}
        self._notifications = 0
        self._last_error = None
        self._listeners = []
        self._watched = None
        self._last_target = None
        self._inspected = set()
        self._started = time.monotonic()
        super().__init__(*args, **kwargs)
        self._emit("start")
        self._tasks.add(task.loop(task.sequence(task.delay(0.1), task.run(self._poll))))

    def _emit(self, event, **fields):
        fields.update(event=event, ms=round((time.monotonic() - self._started) * 1000))
        LOGGER.info("LCXL3_PRESET " + json.dumps(fields, default=str))

    def _detach(self):
        self._clear_listeners()
        self._last_target = None
        if self._track is not None:
            try:
                if liveobj_valid(self._track):
                    self._track.remove_devices_listener(self._on_devices)
            except LIVE_ERRORS:
                pass
            self._track = None
            self._previous.clear()
            self._emit("detach")

    def _clear_listeners(self):
        for obj, event, callback in self._listeners:
            try:
                if liveobj_valid(obj):
                    getattr(obj, "remove_" + event + "_listener")(callback)
            except LIVE_ERRORS:
                pass
        self._listeners.clear()
        self._watched = None

    def _report_target(self, browser):
        try:
            target = browser.hotswap_target
            slot = next((i for i, device in enumerate(self._track.devices, 1)
                         if _same(target, device)), None)
            self._emit("hotswap", slot=slot, same_target=_same(self._last_target, target),
                       target_type=type(target).__name__,
                       title=target.name if slot else None)
            self._last_target = target
        except LIVE_ERRORS as error:
            self._emit("target_error", error=repr(error))

    def _listen(self, obj, event, label):
        def callback(*unused):
            if event == "hotswap_target":
                self._report_target(obj)
            else:
                self._emit("notification", target=label, topic=event)

        try:
            getattr(obj, "add_" + event + "_listener")(callback)
            self._listeners.append((obj, event, callback))
        except LIVE_ERRORS as error:
            self._emit("listen_error", target=label, topic=event, error=repr(error))

    def _watch(self):
        devices = tuple(d for d in self._track.devices if d.class_name in (
            "InstrumentVector", "InstrumentMeld", "Drift", "Saturator",
            "MxDeviceAudioEffect", "MxDeviceInstrument"))
        if self._watched is not None and len(devices) == len(self._watched) and all(
                _same(a, b) for a, b in zip(devices, self._watched)):
            return
        self._clear_listeners()
        browser = Live.Application.get_application().browser
        for obj in devices + (browser,):
            label = "browser" if obj is browser else obj.class_name
            attrs = dir(obj)
            if label not in self._inspected:
                self._inspected.add(label)
                self._emit("available", target=label, members=[
                    x for x in attrs if x.startswith("add_") or "preset" in x or "hotswap" in x])
            events = ("hotswap_target",) if obj is browser else ("name", "parameters")
            for event in events:
                self._listen(obj, event, label)
        self._watched = devices

    def _poll(self):
        try:
            song = self.song
            track = (song() if callable(song) else song).view.selected_track
            if track.name != TRACK_NAME:
                self._detach()
                return
            if not _same(self._track, track):
                self._detach()
                track.add_devices_listener(self._on_devices)
                self._track = track
                self._emit("attach")
            self._scan("poll")
            self._watch()
            self._last_error = None
        except LIVE_ERRORS as error:
            if repr(error) != self._last_error:
                self._last_error = repr(error)
                self._emit("poll_error", error=self._last_error)

    def _on_devices(self, *unused):
        self._notifications += 1
        self._emit("devices", number=self._notifications)
        try:
            self._scan("devices")
        except LIVE_ERRORS as error:
            self._emit("read_error", error=repr(error))

    def _scan(self, source):
        current = {}
        for index, device in enumerate(self._track.devices):
            if device.class_name == "PluginDevice":
                continue
            params = tuple(device.parameters)
            values = tuple(p.value for p in params)
            name = device.name
            old_device, old_name, old_params, old_values = self._previous.get(
                index, (None, None, (), ()))
            same = _same(old_device, device)
            current[index] = (device, name, params, values)
            if same and name == old_name and values == old_values and source == "poll":
                continue
            changed = [i for i, v in enumerate(values)
                       if i >= len(old_values) or v != old_values[i]]
            self._emit("sample", source=source, slot=index + 1, kind=device.class_name,
                       title=name, previous=old_name, same_device=same,
                       same_params=sum(_same(a, b) for a, b in zip(old_params, params)),
                       count=len(params), changed=len(changed),
                       examples=[(params[i].name, values[i]) for i in changed[:3]])
        for index in self._previous.keys() - current.keys():
            self._emit("removed", slot=index + 1, previous=self._previous[index][1])
        self._previous = current

    def disconnect(self):
        self._detach()
        self._emit("stop")
        super().disconnect()
