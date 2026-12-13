# Responding to AuraGuard alerts and link loss

Source basis: AuraGuard device behaviour documented in docs/specs/MASTER_SPEC_V2.md and docs/PROTOCOL.md.

## Why it matters

The wearable sends a heartbeat every second. The room unit raises a link-loss warning after five seconds of silence. An alert describes what the sensors reported, not what happened to the baby, so every alert ends with a person looking at the baby.

## Caregiver steps

- Treat a fall alert as real until you have seen the baby, even if it may have been a test press.
- On a link-loss warning, check on the baby first, then check the wearable's power and distance from the room unit.
- Press ACK on the room unit only after you have checked on the baby.
- If alerts repeat without a visible cause, note the times and report them so thresholds can be recalibrated.
- Do not rely on the monitor as the only supervision for a high-risk baby.

## Seek medical care if

- An alert coincides with any danger sign such as breathing difficulty, colour change, or unresponsiveness.
