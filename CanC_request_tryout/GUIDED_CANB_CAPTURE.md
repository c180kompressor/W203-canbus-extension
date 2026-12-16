# W203 CAN B Guided Capture

This workflow records steering-wheel buttons and instrument-cluster (IC) page
changes with timed labels. The Python host never transmits a CAN frame. The
passive monitor mode is listen-only; the focused Audio/Telephone mode runs the
usual application firmware and therefore retains its normal transmissions.

## Before the capture

1. Keep the car parked in a ventilated location. Ignition on and engine off is
   preferred.
2. Connect the MCP2515 interface to CAN B. The monitor sketch uses CS pin 8,
   83.3 kbit/s CAN, and a 16 MHz MCP2515 clock configuration.
3. Do not run Xentry, an ELM adapter, or another diagnostic application during
   the experiment.
4. Flash `CanC_request_tryout.ino`. This version selects CAN B, calls the
   MCP2515 listen-only mode, and sends compact frame records at 500000 baud.
5. Install the one Python dependency:

   ```powershell
   python -m pip install -r requirements.txt
   ```

Listen-only mode prevents the MCP2515 from sending data or acknowledgements.
It does not protect against incorrect wiring, shorts, or an incorrectly
configured transceiver.

## Run

Close the Arduino Serial Monitor before starting. It cannot share the COM port.

```powershell
python guided_can_capture.py --port COM10
```

Change `COM10` if Windows assigned another port. The recorder will:

1. Tell you to begin on the IC Audio page and record a stable baseline.
2. Tell you when to press the next-page arrow. After each press, type the name
   of the page shown in the cluster.
3. Continue until the page cycle returns to Audio, then repeat the learned
   cycle for confirmation.
4. Return to Audio and record three isolated presses of all eight controls:
   scroll up, scroll down, page forward, page backward, volume up, volume
   down, phone answer, and phone end.

Wait for the `NOW` prompt before each action. Press and release the requested
button once. Do not operate other controls during a timed recording window.
The script asks you to restore Audio after controls that can change pages.

For held-button behavior, add:

```powershell
python guided_can_capture.py --port COM10 --include-long-press
```

To skip the page survey and record only scroll Up/Down on both Audio and
Telephone, run:

```powershell
python guided_can_capture.py --port COM10 --scroll-only
```

The preferred focused follow-up also tests the known `0x1D0` packet `0x27`
rules with three explicit leave/enter cycles for each page:

```powershell
python guided_can_capture.py --port COM10 --baud 115200 --focused-audio-phone
```

That sequence tests Scroll Up/Down on Audio, leaves and re-enters Audio, then
does the same on Telephone. It does not traverse, assume, or test Hidden Menu.
Before running it, flash `ARDUINO_CODE/ARDUINO_CODE.ino`, which now has
`GUIDED_CANB_TRACE` enabled and traces received `0x1A8` and `0x1D0` frames.
Do not flash the passive `CanC_request_tryout.ino` for this focused mode.
After testing, comment out `#define GUIDED_CANB_TRACE` to remove the extra
serial output from normal operation.

## Output

Every run creates a folder such as:

```text
captures/w203_canb_20260718_153000/
  capture.log
  events.csv
  session.json
```

`capture.log` uses the same timestamped frame layout as the older repository
logs. `events.csv` contains the exact start/end time and label for every trial.
An interrupted run still saves all completed events.

Analyze a completed run with:

```powershell
python analyze_guided_capture.py captures\w203_canb_20260718_153000
```

This creates:

```text
analysis.md
analysis.json
```

The report checks, but does not blindly assume, these existing hypotheses:

| Behavior | Candidate encoding |
|---|---|
| All steering buttons | CAN ID `0x1A8`, byte index 0 |
| Scroll up / down | `0x01` / `0x02` |
| Page forward / backward | `0x04` / `0x08` |
| Volume up / down | `0x10` / `0x20` |
| Phone answer / end | `0x40` / `0x80` |
| Button release | `0x00` |
| IC page transitions | CAN ID `0x1D0`, packet `0x27` |

`0x1CA` may echo some controls from the instrument cluster, but it is not the
primary eight-button message.

Page transitions may be events rather than a permanent page-status broadcast.
The analyzer reports Audio, Telephone, and exact-page status as unverified
unless repeated direct evidence supports them. Weak correlations are not
presented as firmware-ready mappings.
