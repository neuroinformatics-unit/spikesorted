# Bad-channel detection

Bad channel detection outputs are stored in the
subject, session or shank folder of the `bad_channel_detection` folder.

If multiple sessions are passed and `combine_sessions` is included in the Config
file, the union of bad channels across sessions is also saved for each shank.

## Outputs

### Per-session CSVs

For each shank, `all_channels.csv` lists every channel in recording order.
`bad_channels.csv` contains the subset identified as bad by SpikeInterface.
If no channels are flagged, `bad_channels.csv` contains only the header.

Both files use the same columns in this order.

| Column | Contents |
| --- | --- |
| `channel_id` | The channel identifier from the input recording. |
| `label` | SpikeInterface's classification for this session, such as `good`, `dead`, `noise` or `out`. |
| `channel_id_dtype` | The NumPy data type of the channel identifier. |

### `bad_channels.png`

Red arrows on the left mark detected channels by ID and classification.
The plot shows the middle five seconds of the high-pass filtered recording,
or the entire recording if it is shorter. Channels follow probe depth order
when locations are available.

### Bad channels union

The union of all bad channels detected across included sessions. It defines a
shared set of bad channels across the sessions being combined.

The bad channel unions are saved under
`bad-channels-union/shank-<shank_id>/`.

| File | Contents |
| --- | --- |
| `bad_channels.csv` | One row per unique bad channel across sessions, with columns `channel_id` and `channel_id_dtype`. |
| `sessions.yaml` | A `sessions` list naming the contributing sessions and a `date` field recording the generation date as `YYYY-MM-DD`. |

Labels can differ across sessions, so the union omits the `label` column.
If the union is empty, the CSV contains only the header.
