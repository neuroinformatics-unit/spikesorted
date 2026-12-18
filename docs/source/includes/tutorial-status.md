<figure class="ss-terminal">
  <figcaption>Slurm status <span>Example excerpt</span></figcaption>
  <pre tabindex="0">Slurm 4503215 (input_data): <b>COMPLETED</b>
Slurm 4503320 (bad_channel_detection): <b>COMPLETED</b>
Slurm 4503375 (raw_data_quality_metrics): <b>COMPLETED</b>
Slurm 4503374 (preprocessing): <b>COMPLETED</b>
Slurm 4503376 (sorting): <strong>RUNNING</strong></pre>
</figure>

Here, sorting is running as job `4503376`. Use that ID to read its log.
If Snakemake prints `Select jobs to execute...`, it is choosing the next jobs automatically.

:::{dropdown} Why does the status say “not finished”?
Check the last completed step and the queue. A run may still be active, may have been
interrupted, or may have stopped at the step you requested. A deliberate early stop
can leave later steps unfinished.
:::
