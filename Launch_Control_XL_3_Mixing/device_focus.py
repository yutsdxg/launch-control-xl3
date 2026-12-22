import logging
from time import monotonic

from ableton.v3.live import liveobj_valid

DEVICE_CHAIN_VIEW = "Detail/DeviceChain"
GESTURE_GAP = 0.25
LOGGER = logging.getLogger(__name__)
VIEW_ERRORS = (AttributeError, ImportError, RuntimeError, TypeError, ValueError)


class DeviceFocus:
    def __init__(self, application_view=None, clock=monotonic):
        self._application_view = application_view
        self._clock = clock
        self._last_device = None
        self._last_input_at = 0.0
        self._reported_errors = set()

    def _report_once(self, operation, error):
        if operation not in self._reported_errors:
            self._reported_errors.add(operation)
            LOGGER.warning("LCXL3 device focus: %s failed: %s", operation, error)

    def _view(self):
        if self._application_view is None:
            import Live

            self._application_view = Live.Application.get_application().view
        return self._application_view

    def _scroll_to_device(self, track, device, select_device):
        # In Live 12.4, select_device can leave the selection off screen.
        # Approach from one neighbour so Live scrolls the target into view
        # with a single navigation step, regardless of the chain length.
        view = self._application_view
        if view is None or not hasattr(view, "scroll_view"):
            return False
        try:
            devices = tuple(track.devices)
            index = devices.index(device)
            if len(devices) < 2:
                return False
            # Prefer moving forward from a plain device. Moving forward from
            # an expanded rack can enter its chain instead of leaving the rack.
            if index == len(devices) - 1 or (index > 0 and not devices[index - 1].can_have_chains):
                neighbour, direction = devices[index - 1], view.NavDirection.right
            else:
                neighbour, direction = devices[index + 1], view.NavDirection.left
            if track.view.selected_device != neighbour:
                select_device(neighbour, False)
            view.scroll_view(direction, DEVICE_CHAIN_VIEW, False)
            # An open rack can put a nested device in the navigation order.
            return track.view.selected_device == device
        except VIEW_ERRORS as error:
            self._report_once("scroll_view", error)
            return False

    def reveal(self, song, device):
        if not liveobj_valid(device):
            return
        try:
            song_view = song.view
            track = song_view.selected_track
            select_device = getattr(song_view, "select_device", None)
            if not liveobj_valid(track) or select_device is None:
                return
            # A valid direct assignment can still be identified from the chain
            # when Live has not supplied the device's parent.
            if getattr(device, "canonical_parent", None) != track and device not in track.devices:
                return

            now = self._clock()
            device_view = getattr(device, "view", None)
            was_collapsed = getattr(device_view, "is_collapsed", False)
            try:
                view = self._view()
                if (now - self._last_input_at < GESTURE_GAP
                        and liveobj_valid(self._last_device) and device == self._last_device
                        and track.view.selected_device == device
                        and view.is_view_visible(DEVICE_CHAIN_VIEW)):
                    self._last_input_at = now
                    return
                # Bring the chain to the foreground even when it is already visible.
                view.focus_view(DEVICE_CHAIN_VIEW)
            except VIEW_ERRORS as error:
                # Selection is independent of the application view. Retry with a
                # fresh view on the next movement if Live invalidated the old one.
                self._application_view = None
                self._report_once("focus_view", error)

            if not self._scroll_to_device(track, device, select_device):
                select_device(device, False)
            if was_collapsed and not device_view.is_collapsed:
                device_view.is_collapsed = True
            self._last_device = device if self._application_view is not None else None
            self._last_input_at = now
        except VIEW_ERRORS as error:
            self._report_once("select_device", error)
