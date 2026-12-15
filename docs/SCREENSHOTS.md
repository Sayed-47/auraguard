# Screenshots and visual tour

[overview-fall-alert-bench.png](screenshots/overview-fall-alert-bench.png) is a browser capture of the local dashboard on 15 December 2026 with both v2.0 ESP32 boards connected. It shows a bench test: a jolt to the baby unit raised the fall alarm, which is latched in the capture. The serial port name (`COM4`) is visible.

The older [overview preview](screenshots/overview-preview.svg) is an **illustration of the disconnected interface** in the previous layout. It is not a browser capture or evidence that the hardware was connected.

## What the dashboard shows

| View | What to look for | Source |
| --- | --- | --- |
| Overview | Monitor status panel, live signal-strength, sound and motion cards with graphs, one-minute activity chart, device and link heartbeat, session insights, recent events. | Receiver USB logs parsed by the local gateway; the graphs need the v2.0 baby unit's readings. |
| Live feed | Monitoring/alert states, session counts, serial port, most recent receiver line. | Current gateway snapshot. |
| History | Recorded events, filters, search, and CSV export. | Gateway event store and receipt timestamps. |
| Settings | Connection status and browser preferences. | Gateway snapshot and local browser preferences. |

The waiting state in the preview shows `—` for readings because there is no connected receiver. That is expected. Never use a fabricated reading or a static preview to imply that a live device was tested.

## Capture real screenshots

1. Follow [LAB_SETUP.md](LAB_SETUP.md) and connect the room receiver (ESP32 room unit or Uno) to the local gateway.
2. Open `http://127.0.0.1:8000` on the same computer. Wait until the connection state reflects the real device.
3. Capture the **Overview**, **Live feed**, and **History** views with your operating system's screenshot tool. For an alert example, use only a controlled lab test and label the resulting image as a test.
4. Check each image for room names, port paths, timestamps, and activity that should stay private. Crop or redact those details before publishing.
5. Save approved images in `docs/screenshots/` with descriptive names such as `overview-connected.png`, `live-feed.png`, and `history.png`. Replace the preview in the main README only after a real screenshot has been reviewed.

Suggested captions: “Overview with receiver connected in a lab test,” “Live feed showing receiver status,” and “History showing recorded test events.” Mention the test setup and date in a caption if the state could otherwise be mistaken for production monitoring.
