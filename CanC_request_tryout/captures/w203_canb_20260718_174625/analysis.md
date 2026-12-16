# W203 Guided CAN B Analysis

## Capture

- Frames: 1748
- Unique CAN IDs: 2
- Labeled events: 26
- Start: 2026-07-18T17:46:26.087000+02:00
- End: 2026-07-18T17:51:01.049000+02:00

## Steering-wheel buttons

Primary mapping: MRM_A2, CAN ID `0x1A8`, zero-based byte index `0`; `0x00` is release.

| Button | Expected | Matching trials | Release seen | Result |
|---|---:|---:|---:|---|
| scroll_up | `0x01` | 6/6 | 6/6 | verified |
| scroll_down | `0x02` | 6/6 | 6/6 | verified |
| page_forward | `0x04` | 0/0 | 0/0 | not fully verified |
| page_backward | `0x08` | 0/0 | 0/0 | not fully verified |
| volume_up | `0x10` | 0/0 | 0/0 | not fully verified |
| volume_down | `0x20` | 0/0 | 0/0 | not fully verified |
| phone_answer | `0x40` | 0/0 | 0/0 | not fully verified |
| phone_end | `0x80` | 0/0 | 0/0 | not fully verified |

### Scroll controls by page

| IC page | Button | Expected | Matching trials | Result |
|---|---|---:|---:|---|
| audio | scroll_up | `0x01` | 3/3 | verified |
| audio | scroll_down | `0x02` | 3/3 | verified |
| phone | scroll_up | `0x01` | 3/3 | verified |
| phone | scroll_down | `0x02` | 3/3 | verified |

### Data-driven button candidates

| Label | CAN ID | Byte | Value | Trial coverage | Score |
|---|---:|---:|---:|---:|---:|
| scroll_up | `0x1A8` | 0 | `0x01` | 6/6 | 4.000 |
| scroll_up | `0x1A8` | 0 | `0x00` | 6/6 | 2.000 |
| scroll_up | `0x1A8` | 1 | `0x00` | 6/6 | 2.000 |
| scroll_down | `0x1A8` | 0 | `0x02` | 6/6 | 4.000 |
| scroll_down | `0x1A8` | 0 | `0x00` | 6/6 | 2.000 |
| scroll_down | `0x1A8` | 1 | `0x00` | 6/6 | 2.000 |

## Instrument-cluster pages

**Conclusion:** No verified absolute page signal was observed. Page-forward/backward events can update a relative state machine only after software is given a known starting page.

| Requirement | Verified | Evidence |
|---|---|---|
| Exact current page | no | No absolute page field has been established |
| Audio page | no | 0 enter / 0 leave events |
| Telephone page | no | 0 enter / 0 leave events |

Observed page-forward cycle: `audio -> page_after_audio -> phone -> page_after_phone -> phone`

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
| phone | - | - | - | - | - | none |
