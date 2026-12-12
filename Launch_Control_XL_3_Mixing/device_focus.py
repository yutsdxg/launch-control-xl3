from time import monotonic

from ableton.v3.live import liveobj_valid

DEVICE_CHAIN_VIEW = "Detail/DeviceChain"
GESTURE_GAP = 0.25


class DeviceFocus:
    def __init__(self, application_view=None, clock=monotonic):
        self._application_view = application_view
        self._clock = clock
        self._last_device = None
        self._last_input_at = 0.0

    def reveal(self, song, device):
        if not liveobj_valid(device):
            return
        try:
            song_view = song.view
            track = song_view.selected_track
            if not liveobj_valid(track) or device.canonical_parent != track:
                return
            if self._application_view is None:
                from Live.Application import get_application

                self._application_view = get_application().view

            now = self._clock()
            application_view = self._application_view
            visible = application_view.is_view_visible(DEVICE_CHAIN_VIEW)
            if (visible and now - self._last_input_at < GESTURE_GAP
                    and liveobj_valid(self._last_device) and device == self._last_device
                    and track.view.selected_device == device):
                self._last_input_at = now
                return

            device_view = getattr(device, "view", None)
            was_collapsed = getattr(device_view, "is_collapsed", False)
            if not visible:
                application_view.show_view(DEVICE_CHAIN_VIEW)
            # Re-select on a new movement, even if manual scrolling left the device selected.
            # This selection does not request a new appointed device (the blue hand).
            song_view.select_device(device, False)
            if was_collapsed and not device_view.is_collapsed:
                device_view.is_collapsed = True
            self._last_device = device
            self._last_input_at = now
        except (AttributeError, ImportError, RuntimeError, TypeError, ValueError):
            # View changes are optional for an input, including while Live removes a device.
            return
