# W203 Guided CAN B Analysis

## Capture

- Frames: 177651
- Unique CAN IDs: 53
- Labeled events: 51
- Start: 2026-07-18T16:29:05.473000+02:00
- End: 2026-07-18T16:42:02.663000+02:00

## Steering-wheel buttons

Primary mapping: MRM_A2, CAN ID `0x1A8`, zero-based byte index `0`; `0x00` is release.

| Button | Expected | Matching trials | Release seen | Result |
|---|---:|---:|---:|---|
| scroll_up | `0x01` | 0/0 | 0/0 | not fully verified |
| scroll_down | `0x02` | 0/0 | 0/0 | not fully verified |
| page_forward | `0x04` | 3/3 | 3/3 | verified |
| page_backward | `0x08` | 3/3 | 3/3 | verified |
| volume_up | `0x10` | 3/3 | 3/3 | verified |
| volume_down | `0x20` | 3/3 | 3/3 | verified |
| phone_answer | `0x40` | 3/3 | 3/3 | verified |
| phone_end | `0x80` | 3/3 | 3/3 | verified |

### Data-driven button candidates

| Label | CAN ID | Byte | Value | Trial coverage | Score |
|---|---:|---:|---:|---:|---:|
| page_forward | `0x1A8` | 0 | `0x04` | 3/3 | 4.000 |
| page_forward | `0x017` | 2 | `0x56` | 3/3 | 3.778 |
| page_forward | `0x017` | 0 | `0x86` | 3/3 | 3.029 |
| page_backward | `0x017` | 2 | `0x55` | 3/3 | 4.000 |
| page_backward | `0x1A8` | 0 | `0x08` | 3/3 | 4.000 |
| page_backward | `0x014` | 1 | `0x80` | 3/3 | 2.935 |
| volume_up | `0x1A8` | 0 | `0x10` | 3/3 | 4.000 |
| volume_up | `0x1CA` | 1 | `0x10` | 3/3 | 4.000 |
| volume_up | `0x006` | 4 | `0x0C` | 3/3 | 3.867 |
| volume_down | `0x017` | 2 | `0x53` | 3/3 | 4.000 |
| volume_down | `0x1A8` | 0 | `0x20` | 3/3 | 4.000 |
| volume_down | `0x1CA` | 1 | `0x20` | 3/3 | 4.000 |
| phone_answer | `0x1A8` | 0 | `0x40` | 3/3 | 4.000 |
| phone_answer | `0x1CA` | 1 | `0x40` | 3/3 | 4.000 |
| phone_answer | `0x017` | 0 | `0x82` | 3/3 | 3.469 |
| phone_end | `0x1A8` | 0 | `0x80` | 3/3 | 4.000 |
| phone_end | `0x1CA` | 1 | `0x80` | 3/3 | 4.000 |
| phone_end | `0x017` | 2 | `0x51` | 3/3 | 3.733 |

## Instrument-cluster pages

**Conclusion:** No verified absolute page signal was observed. Page-forward/backward events can update a relative state machine only after software is given a known starting page.

| Requirement | Verified | Evidence |
|---|---|---|
| Exact current page | no | No absolute page field has been established |
| Audio page | no | 0 enter / 0 leave events |
| Telephone page | no | 0 enter / 0 leave events |

Observed page-forward cycle: `audio -> navi -> malfunctions_page -> settings -> trip_computer -> phone -> hidden_menu -> main_odometer -> audio`

### Known `0x1D0` page events

| Timestamp | Decoded event | Labeled transition | CAN data |
|---|---|---|---|
| - | No known packet-`0x27` patterns observed | - | - |

### Conservative stable-state candidates

A row requires the same value to dominate at least 90% of frames on every
visit to that page and rarely dominate other pages. Rows remain provisional;
an empty page means no reproducible candidate passed this filter.

| Page | CAN ID | Byte | Value | Visits | Minimum dominance | Other-page rate |
|---|---:|---:|---:|---:|---:|---:|
| audio | - | - | - | - | - | none |
| navi | - | - | - | - | - | none |
| malfunctions_page | - | - | - | - | - | none |
| settings | - | - | - | - | - | none |
| trip_computer | - | - | - | - | - | none |
| phone | - | - | - | - | - | none |
| hidden_menu | - | - | - | - | - | none |
| main_odometer | - | - | - | - | - | none |
