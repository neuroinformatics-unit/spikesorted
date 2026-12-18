Choose one setup command to run in your terminal. It copies editable YAML files
into `my-project/`. If you already have your configs, <a href="#run">skip to the run example</a>.

::::{tab-set}
:::{tab-item} Local

```bash
spikesorted setup-project
```

Creates `np-standard-kilosort4.yaml`. Edit it to choose the steps and sorter for your recordings.
:::
:::{tab-item} SWC cluster

```bash
spikesorted setup-project-swc --slurm
```

Creates `np-standard-kilosort4.yaml` and `default-slurm-swc.yaml`.
Run from storage that the compute nodes can access.
:::
:::{tab-item} Other cluster

```bash
spikesorted setup-project --slurm
```

Creates `np-standard-kilosort4.yaml` and `default-slurm.yaml`.
Check partition names, GPU requests and resource limits against your cluster.
:::
::::

:::{admonition} Config discovery
:class: tip

Keep exactly one pipeline config in the working directory for automatic discovery.
Slurm runs also need one matching profile or an explicit profile path.
A profile on disk alone never submits jobs.
:::
