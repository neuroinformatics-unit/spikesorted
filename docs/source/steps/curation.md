---
orphan: true
---

# Curation

The curation step labels each sorted unit, ready for review in
[spikeinterface-gui](https://spikeinterface-gui.readthedocs.io/en/latest/).
Units are only labelled; none are removed or merged.

It loads the postprocessing sorting analyzer and runs each method in the
config's `curation` section. Each method's options are passed directly to its
SpikeInterface function:

| Method | SpikeInterface function | Labels |
| --- | --- | --- |
| `bombcell` | `spikeinterface.curation.bombcell_label_units` | `noise`, `mua`, `good`, `non_soma` |
| `unitrefine` | `spikeinterface.curation.unitrefine_label_units` | `noise`, `mua`, `sua`, with a probability |
| `threshold_metrics` | `spikeinterface.curation.threshold_metrics_label_units` | `good`, `noise` by default |

```yaml
curation:
  bombcell: {}  # SpikeInterface's default Bombcell thresholds
  unitrefine:  # HuggingFace repos or local model paths
    noise_neural_classifier: SpikeInterface/UnitRefine_noise_neural_classifier
    sua_mua_classifier: SpikeInterface/UnitRefine_sua_mua_classifier
  threshold_metrics:
    thresholds:
      presence_ratio:
        greater: 0.9
      isi_violations_ratio:
        less: 0.5
      amplitude_cutoff:
        less: 0.1
```

The labels are saved to `unit_labels.csv` in each session/shank's curation
directory, with one column per method.
