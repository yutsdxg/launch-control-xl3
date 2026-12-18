"""One reset per physical control per press, shared by both assignment modes."""

from ableton.v3.control_surface import Component
from ableton.v3.live import liveobj_valid

from .display import send_display, send_unassigned_display
from .preset_snapshots import LIVE_ERRORS


class ResetGesture:
    def __init__(self, snapshots):
        self.snapshots = snapshots
        self.used = set()

    def claim(self, name, value):
        if type(value) is not int or not 0 <= value <= 127 or name in self.used:
            return False
        if name.startswith("encoder_") and value == 64:
            return False
        self.used.add(name)
        return True

    def restore(self, parameter):
        if not parameter.is_enabled:
            return "Disabled"
        value = self.snapshots.lookup(parameter) if self.snapshots is not None else None
        if value is None or not parameter.min <= value <= parameter.max:
            return "No Snapshot"
        if parameter.value != value:
            parameter.value = value
        return "RESET {}".format(parameter)


class ResettableAssignments(Component):
    _reset_gesture = None

    def set_reset_gesture(self, gesture):
        self._reset_gesture = gesture

    def _reveal_reset_device(self, name, parameter):
        """Modes with device navigation override this. Legacy keeps its view."""

    def _handle_reset(self, name, value):
        gesture = self._reset_gesture
        if gesture is None:
            return False
        if not gesture.claim(name, value):
            return True
        command = self._display_commands.get(name)
        try:
            parameter = self._reset_parameter(name)
            if not liveobj_valid(parameter):
                send_unassigned_display(command, name)
                return True
            result = gesture.restore(parameter)
            owner = getattr(parameter, "canonical_parent", None)
            title = getattr(owner, "name", "") or name.replace("_", " ").title()
            send_display(command, (title, parameter.name, result), trigger=True)
            self._reveal_reset_device(name, parameter)
        except LIVE_ERRORS:
            send_display(command, (name.replace("_", " ").title(), "Cannot Reset", ""), trigger=True)
        return True
