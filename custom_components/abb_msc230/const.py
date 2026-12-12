"""Constants for ABB MSC230."""

DOMAIN = "abb_msc230"

CONF_CONTROL_MODE = "control_mode"
MODE_ECO_SPEED = "eco_speed"  # fan sets eco program speed, knob not used
MODE_MIN_SPEED = "min_speed"  # fan sets minimum power, knob still usable

# Seconds to wait after the last change before writing to the device
WRITE_DELAY = 3.0
# Seconds between retries of a failed write, then changes are discarded
WRITE_RETRY_DELAYS = (10, 30, 60)
