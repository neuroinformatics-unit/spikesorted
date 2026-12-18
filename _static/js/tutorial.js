(() => {
  const builder = document.querySelector(".ss-builder");
  const python = builder.dataset.interface === "python";
  const example = builder.nextElementSibling;
  const code = example.querySelector("pre");
  const setupTabs = document.querySelectorAll("#configure .sd-tab-set > input");
  const otherPage = document.querySelector(".ss-interfaces a:not([aria-current])");
  const destination = otherPage.href;

  builder.innerHTML = `
    <fieldset class="ss-modes">
      <legend class="visually-hidden">Run on</legend>
      <label><input type="radio" name="execution" value="local" checked>Local</label>
      <label><input type="radio" name="execution" value="slurm">Slurm</label>
      ${python ? "" : '<label><input type="radio" name="execution" value="sbatch">Slurm + sbatch</label>'}
    </fieldset>
    <div class="ss-options">
      <label hidden>Cluster
        <select name="cluster">
          <option value="other">Other cluster</option>
          <option value="swc">SWC</option>
        </select>
      </label>
      <label>Sessions
        <select name="sessions">
          <option value="one">One session</option>
          <option value="two">Two sessions</option>
        </select>
      </label>
      <label>Config files
        <select name="config">
          <option value="auto">Find automatically</option>
          <option value="paths">Explicit paths</option>
        </select>
      </label>
      <label>Stop after
        <select name="until">
          <option value="">Full pipeline</option>
          <option value="input_data">Input data</option>
          <option value="bad_channel_detection">Bad channel detection</option>
          <option value="raw_data_quality_metrics">Raw data metrics</option>
          <option value="preprocessing">Preprocessing</option>
          <option value="sorting">Sorting</option>
        </select>
      </label>
    </div>
    <div class="ss-actions">
      <label><input type="checkbox" name="dry"> Dry run</label>
      <a href="${destination}#run">View in ${python ? "Bash" : "Python"} →</a>
    </div>
    <p class="ss-hint" role="status"></p>`;
  builder.append(example);
  const otherExample = builder.querySelector("a");
  const field = name => builder.querySelector(`[name="${name}"]`);
  const dry = field("dry");
  const modes = [...builder.querySelectorAll('[name="execution"]')];
  const query = new URLSearchParams(location.search);
  const configName = "np-standard-kilosort4.yaml";
  const output = "derivatives/sub-001";

  function bashExample(paths, config, slurm, batch, until) {
    const lines = ["spikesorted", "--sessions " + paths.join(" \\\n               "),
      "--output-path " + output];
    if (config) lines.push("--config-path " + config);
    if (slurm && (!batch || config)) lines.push(config ? "--slurm " + slurm : "--slurm");
    if (batch) lines.push("--sbatch");
    if (until) lines.push("--until " + until);
    if (dry.checked) lines.push("--dry-run");
    return lines.join(" \\\n    ");
  }

  function pythonExample(paths, config, slurm, until) {
    const recordings = paths.length === 1 ? JSON.stringify(paths[0])
      : "[\n            " + paths.map(path => JSON.stringify(path)).join(",\n            ") + ",\n        ]";
    const args = [
      "recordings=" + recordings,
      "config_path=" + (config ? JSON.stringify(config) : "None"),
      "output_path=" + JSON.stringify(output),
    ];
    if (slurm) args.push("slurm=" + (config ? JSON.stringify(slurm) : "True"));
    if (until) args.push("until=" + JSON.stringify(until));
    if (dry.checked) args.push("dry_run=True");
    return `import spikesorted

if __name__ == "__main__":
    exit_code = spikesorted.run_spikesorted(
        ${args.join(",\n        ")},
    )`;
  }

  function update() {
    const mode = modes.find(input => input.checked).value;
    const batch = mode === "sbatch";
    const config = field("config").value === "paths" ? configName : null;
    const cluster = field("cluster");
    cluster.parentElement.hidden = mode === "local";
    const profile = cluster.value === "swc" ? "default-slurm-swc.yaml" : "default-slurm.yaml";
    const slurm = mode === "local" ? null : profile;
    const setup = slurm ? (cluster.value === "swc" ? 1 : 2) : 0;
    setupTabs[setup].checked = true;
    const paths = ["rawdata/sub-001/ses-001/ephys"];
    if (field("sessions").value === "two") paths.push("rawdata/sub-001/ses-002/ephys");
    const until = field("until").value;
    if (batch) dry.checked = false;
    dry.disabled = batch;
    const hints = [];
    if (slurm) hints.push("Using " + (config ? profile : "the Slurm profile in the project folder") + ".");
    if (batch) hints.push("For a dry run, switch to Slurm. Batch submission is CLI only.");
    if (paths.length > 1) hints.push("The default config sorts sessions separately. To concatenate, enable combine_sessions.");
    if (dry.checked) hints.push("Preview only. No pipeline jobs will run.");
    builder.querySelector(".ss-hint").textContent = hints.join(" ");
    code.textContent = python ? pythonExample(paths, config, slurm, until)
      : bashExample(paths, config, slurm, batch, until);

    const options = new URLSearchParams({
      mode: batch ? "slurm" : mode, cluster: cluster.value,
      sessions: field("sessions").value, config: field("config").value, until,
    });
    if (dry.checked) options.set("dry", "1");
    otherExample.href = destination + "?" + options + "#run";
    const section = [...document.querySelectorAll(".ss-route a")].find(link => link.hash === location.hash);
    otherPage.href = destination + "?" + options + (section ? section.hash : "");
  }

  for (const name of ["sessions", "config", "until", "cluster"]) {
    const select = field(name);
    if ([...select.options].some(option => option.value === query.get(name))) {
      select.value = query.get(name);
    }
  }
  dry.checked = query.get("dry") === "1";
  if (query.get("mode") === "slurm") {
    modes[1].checked = true;
  }
  setupTabs.forEach((tab, index) => tab.addEventListener("change", () => {
    if (index) field("cluster").value = index === 1 ? "swc" : "other";
    if (!index || modes[0].checked) modes[index === 0 ? 0 : 1].checked = true;
    update();
  }));
  builder.addEventListener("change", update);
  window.addEventListener("hashchange", update);
  update();

  for (const block of document.querySelectorAll(".highlight-bash, .highlight-python")) {
    const pre = block.querySelector("pre");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ss-copy";
    button.textContent = "Copy";
    button.setAttribute("aria-live", "polite");
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(pre.textContent.trimEnd());
        button.textContent = "Copied";
      } catch {
        window.getSelection().selectAllChildren(pre);
        button.textContent = "Text selected";
      }
      setTimeout(() => { button.textContent = "Copy"; }, 1800);
    });
    block.prepend(button);
  }
})();
