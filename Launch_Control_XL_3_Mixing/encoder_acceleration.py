"""Acceleration for continuous parameters driven by relative encoders."""

from math import isfinite

from . import encoder_config
from .special_parameters import is_handled_special_parameter


def encoder_acceleration_enabled(parameter):
    if not encoder_config.ENCODER_ACCELERATION_ENABLED or parameter is None:
        return False
    strength = encoder_config.ENCODER_ACCELERATION_STRENGTH
    if type(strength) not in (int, float) or not 0.0 < strength < float("inf"):
        return False
    try:
        return not getattr(parameter, "is_quantized", False) and not is_handled_special_parameter(parameter)
    except (AttributeError, RuntimeError):
        return False


def accelerated_encoder_delta(delta):
    magnitude = abs(delta)
    if magnitude <= 1:
        return delta
    strength = min(127.0, encoder_config.ENCODER_ACCELERATION_STRENGTH)
    distance = min(127, magnitude * (1.0 + strength * (magnitude - 1)))
    return distance if delta > 0 else -distance


def encoder_target(current, minimum, maximum, delta):
    width = maximum - minimum
    if not all(isfinite(value) for value in (current, minimum, maximum, width)) or width <= 0.0:
        return None
    return max(minimum, min(maximum, current + delta * (width / 127.0)))
