# ABB MSC230 for Home Assistant

![ABB MSC230](images/banner.png)

Home Assistant integration for the [ABB MSC230 Bluetooth speed controller](https://new.abb.com/low-voltage/products/wiringaccessories/speed-controller). It uses the Home Assistant Bluetooth stack. Tested with a local Bluetooth adapter; ESPHome Bluetooth proxies are untested.

## Installation

In Home Assistant open Settings → Marketplace and add `https://github.com/Kegetys/msc230-hass` as a custom repository. Install the integration and restart Home Assistant.

The device is discovered automatically. During setup, turn the knob all the way to the left when the LED starts blinking to accept pairing. Setup then sets every hour of the device's calendar to the eco program.

### Pairing and the Bluetooth agent

BlueZ only allows bonding while a pairing agent is registered, and Home Assistant doesn't register one. During setup the integration therefore registers its own agent as the default BlueZ agent for the pairing step (usually a few seconds, at most about 90 seconds), then removes it. The agent accepts every request, because pairing is confirmed with the knob.

What this means for you:

- While setup is pairing, any other Bluetooth device that tries to pair with the Home Assistant host at that moment is accepted as well. This only happens during a setup you start yourself.
- If another program on the host has a default agent, ours replaces it during pairing, and BlueZ restores it afterwards.
- The agent is only used with local Bluetooth adapters. Pairing through an ESPHome Bluetooth proxy is untested.

## Entities

- **Fan**: sets the speed according to the control mode.
- **Minimum speed**: a value kept only in Home Assistant. Fan speeds 1–100 % are scaled to the range from this value up to 100 %, so the fan never runs below the speed at which it starts turning.
- **Allow off from knob**: lets the off position of the physical knob turn the fan off at any time.
- **LED brightness**: brightness of the device's LED. When **LED follows speed** is on, this is the maximum brightness.
- **LED follows speed**: every speed change also sets the LED brightness to the maximum brightness × the fan percentage.
- **Synchronized**: on when all changes have been written to the device.
- **Speed**: the speed the fan is actually running at, read from the device's advertisement and scaled like the fan (0 % when turned off with the knob). The unscaled value is in the `device_speed` attribute.

## Control mode (integration options)

- **Eco speed** (default): the fan speed is written as the eco program speed, and the knob is not used (LED green).
- **Minimum speed**: the fan speed is written as the device's minimum power, and the physical knob can be used to increase the speed from there (LED red).

The device can't be turned off from software (even zero speed powers the motor a little), so the fan entity has no off. Use the off position of the physical knob instead (see **Allow off from knob**); the fan then shows as off. A change is written to the device a few seconds after the last adjustment.
