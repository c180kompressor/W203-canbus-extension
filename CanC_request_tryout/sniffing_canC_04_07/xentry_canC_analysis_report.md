# Xentry CAN-C sniffing analysis - 2026-07-04

Baselines used for CAN-C comparison: `canC_no_xentry.txt` and `canC_xentry_connected_iddle.txt`.

## Important log structure finding
Several activity files are concatenated captures. They contain an initial `CAN B monitor listening...` segment and a later `CAN C monitor listening...` segment. The CAN-B segments have many low IDs such as 0x0, 0x2, 0xC, 0x1B2 etc. Those must not be compared against the CAN-C baselines. The CAN-C conclusion below uses only frames after the `CAN C monitor listening...` marker in each file.

## Segment inventory
### canC_no_xentry.txt
- segment 0: bus=C, starts at line 3, frames=1305, duration=6.571s, unique_ids=22
### canC_xentry_connected_iddle.txt
- segment 0: bus=C, starts at line 6, frames=967, duration=4.837s, unique_ids=19
### canC_ecu_control_init_comm_xentry.txt
- segment 0: bus=B, starts at line 8, frames=7794, duration=38.750s, unique_ids=51
- segment 1: bus=C, starts at line 7804, frames=8449, duration=43.473s, unique_ids=22
### canC_ecu_fault_codes_xentry.txt
- segment 0: bus=B, starts at line 2, frames=4004, duration=20.560s, unique_ids=50
- segment 1: bus=C, starts at line 4008, frames=4594, duration=23.799s, unique_ids=22
### canC_ecu_live_data_xentry.txt
- segment 0: bus=B, starts at line 2, frames=8775, duration=64.694s, unique_ids=51
- segment 1: bus=B, starts at line 8783, frames=3741, duration=19.644s, unique_ids=50
- segment 2: bus=C, starts at line 12526, frames=5061, duration=25.965s, unique_ids=22
### canC_ecu_control_unit_adaptations_xentry.txt
- segment 0: bus=B, starts at line 5, frames=9663, duration=63.853s, unique_ids=51
- segment 1: bus=C, starts at line 9671, frames=6949, duration=35.513s, unique_ids=22
### canC_clutch_check.txt
- segment 0: bus=B, starts at line 7, frames=3115, duration=16.076s, unique_ids=50
- segment 1: bus=C, starts at line 3124, frames=2468, duration=12.463s, unique_ids=22

## CAN-C-only comparison
CAN-C baseline IDs: 0x200 0x208 0x210 0x212 0x232 0x236 0x238 0x240 0x248 0x24C 0x270 0x300 0x308 0x312 0x328 0x408 0x40E 0x410 0x412 0x580 0x608 0x6FA

### canC_ecu_control_init_comm_xentry.txt
- CAN-C frames: 8449
- CAN-C unique IDs: 22
- New CAN-C IDs vs baseline: none
- Payloads not seen in short baseline: 876
- Known KWP/OBD diagnostic request/response IDs seen: none
- Top changed payload IDs: 0x312:359 frames/31 payloads, 0x236:302 frames/32 payloads, 0x212:107 frames/1 payloads, 0x238:78 frames/16 payloads, 0x300:11 frames/3 payloads, 0x412:10 frames/1 payloads, 0x408:7 frames/1 payloads, 0x208:2 frames/1 payloads

### canC_ecu_fault_codes_xentry.txt
- CAN-C frames: 4594
- CAN-C unique IDs: 22
- New CAN-C IDs vs baseline: none
- Payloads not seen in short baseline: 644
- Known KWP/OBD diagnostic request/response IDs seen: none
- Top changed payload IDs: 0x236:459 frames/45 payloads, 0x410:70 frames/2 payloads, 0x212:68 frames/1 payloads, 0x312:17 frames/9 payloads, 0x408:13 frames/1 payloads, 0x412:7 frames/2 payloads, 0x238:7 frames/5 payloads, 0x208:2 frames/1 payloads

### canC_ecu_live_data_xentry.txt
- CAN-C frames: 5061
- CAN-C unique IDs: 22
- New CAN-C IDs vs baseline: none
- Payloads not seen in short baseline: 236
- Known KWP/OBD diagnostic request/response IDs seen: none
- Top changed payload IDs: 0x236:173 frames/4 payloads, 0x212:29 frames/1 payloads, 0x412:28 frames/1 payloads, 0x300:3 frames/1 payloads, 0x408:3 frames/1 payloads

### canC_ecu_control_unit_adaptations_xentry.txt
- CAN-C frames: 6949
- CAN-C unique IDs: 22
- New CAN-C IDs vs baseline: none
- Payloads not seen in short baseline: 580
- Known KWP/OBD diagnostic request/response IDs seen: none
- Top changed payload IDs: 0x236:402 frames/4 payloads, 0x212:107 frames/1 payloads, 0x410:36 frames/3 payloads, 0x300:12 frames/2 payloads, 0x412:10 frames/2 payloads, 0x408:10 frames/1 payloads, 0x208:2 frames/1 payloads, 0x328:1 frames/1 payloads

### canC_clutch_check.txt
- CAN-C frames: 2468
- CAN-C unique IDs: 22
- New CAN-C IDs vs baseline: none
- Payloads not seen in short baseline: 235
- Known KWP/OBD diagnostic request/response IDs seen: none
- Top changed payload IDs: 0x212:75 frames/1 payloads, 0x308:67 frames/2 payloads, 0x236:66 frames/4 payloads, 0x412:23 frames/1 payloads, 0x300:4 frames/2 payloads

## Interpretation
The CAN-C activity captures do not show a new diagnostic conversation appearing on CAN-C when Xentry enters the engine ECU, reads faults, views live data, or enters adaptations. There are no new CAN-C IDs compared with idle/no-Xentry, and none of the known diagnostic IDs from the project route table appear on CAN-C (`0x702`, `0x49D`, `0x7E0`, `0x7E8`, etc.).

The payload differences on CAN-C are on existing broadcast/status IDs, mainly 0x236, 0x312, 0x212, 0x410, 0x412, 0x300, and similar. These are consistent with normal changing vehicle state and the short duration of the baselines; they are not a request/response diagnostic exchange. The repeated 0x236 values look ISO-TP-like only because the first byte is 0x10, but ID 0x236 is already a normal CAN-C broadcast ID in the baseline.

The evidence therefore points toward Xentry/OpenPort not routing the engine ECU diagnostic session over CAN-D to CAN-C in these captures. Given the two available physical paths, the most likely path is K-line. This is not absolute proof, because a gateway could hide/translate diagnostics without forwarding recognizable frames onto the sniffed CAN-C side, but with the assumption stated in the test, the result supports K-line.

## Caveats
- The logs contain mixed bus segments, so analysis must use the CAN-C segments only.
- The baselines are short, so changed payload values alone are weak evidence. New IDs, known diagnostic IDs, or bursty request/response pairs would be much stronger, and those were not present on CAN-C.
