# Bad-channel detection

Bad channel detection outputs are stored in the
subject, session or shank folder of the `bad_channel_detection` folder.

If multiple sessions are passed and `combine_sessions` is included in the Config
file, the union of bad channels across sessions is also saved for each shank.

## Outputs

### `BAD_CHANNEL_IDS`

The channel IDs identified as bad by the detect-bad-channels step.

Saved as `bad_channel_ids.csv`, with one row per detected bad channel:

| Column | Contents |
| --- | --- |
| `channel_id` | The channel identifier from the input recording. |
| `channel_id_dtype` | The NumPy data type of the channel identifier. |
| `label` | SpikeInterface's classification for this session, such as `dead`, `noise` or `out`. |

If no bad channels are detected, the file contains only the three column headers.

### `BAD_CHANNEL_LABELS`

The classification associated with each channel ID.

Saved as `bad_channel_labels.csv`, with one row for every channel in the input recording:

| Column | Contents |
| --- | --- |
| `channel_id` | The channel identifier from the input recording. |
| `label` | The classification returned by the configured SpikeInterface bad-channel detection method. |
| `channel_id_dtype` | The NumPy data type of the channel identifier. |

If no bad channels are detected, the file still contains every channel, each labeled `good`.

### Bad channels union

The union of all bad channels detected across included sessions. It defines a
shared set of bad channels across the sessions being combined.

Before creating the union, SpikeSorted checks that each session's
`bad_channel_labels.csv` lists the same channel IDs in the same order for that
shank. ID types must match, but their widths can differ. For example, 32-bit
and 64-bit signed integers are compatible. Integer and text IDs are incompatible.

The bad channel unions are saved under
`bad-channels-union/shank-<shank_id>/`.

| File | Contents |
| --- | --- |
| `bad_channel_ids.csv` | One row per unique bad channel across sessions, with columns `channel_id` and `channel_id_dtype`. |
| `sessions.yaml` | A `sessions` list naming the contributing sessions and a `date` field recording the generation date as `YYYY-MM-DD`. |

Labels can differ across sessions. See each session's `bad_channel_ids.csv` for
its classification. If the union is empty, the CSV contains only the two column headers.
