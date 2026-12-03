(() => {
  'use strict';

  const api = window.__TAURI__;
  const invoke = api && api.core ? api.core.invoke : null;
  const listen = api && api.event ? api.event.listen : null;
  const views = {
    render: '<div class="page-intro"><div><h2>Build a surround master</h2><p>Choose a stereo source, set the room layout, then render a multichannel FLAC. The source file stays untouched.</p></div><span class="page-index">SOURCE → MASTER</span></div>' +
      '<div class="render-layout"><div class="work-column"><div class="section-head"><h3>Source signal</h3><span id="source-format">WAITING FOR INPUT</span></div>' +
      '<div class="source-band"><div class="source-copy"><p class="source-name source-empty" id="source-name">No audio selected</p><p class="source-meta" id="source-meta">Stereo WAV, FLAC, AIFF, MP3, M4A and Opus</p><div class="waveform" id="waveform">Select a source to begin</div></div><button class="secondary-button" id="choose-source">Choose audio</button></div>' +
      '<div class="section-head"><h3>Render controls</h3><span>DSP + optional vocal centre</span></div>' +
      '<div class="field-grid"><label class="field"><span class="field-label">Surround layout</span><select id="layout"><option value="7.1">7.1 · eight channels</option><option value="5.1">5.1 · six channels</option></select></label><label class="field"><span class="field-label">Processing profile</span><select id="mode"><option value="adaptive">Adaptive</option><option value="baseline">Baseline</option></select></label><label class="field"><span class="field-label">Preset</span><select id="render-preset"><option value="adaptive.toml">Adaptive</option><option value="default.toml">Default</option><option value="adaptive-ai.toml">Adaptive + HTDemucs</option></select></label><label class="field"><span class="field-label">Output file</span><span class="path-field"><input id="render-output" type="text" readonly placeholder="Choose where to save the FLAC"><button class="secondary-button" id="choose-render-output" type="button">Browse</button></span></label><label class="field"><span class="field-label">Output precision</span><select id="bit-depth"><option value="24">24-bit FLAC</option><option value="16">16-bit FLAC</option></select></label></div>' +
      '<div class="option-line"><label class="check-line"><input id="streaming" type="checkbox"><span>Stream long files to reduce memory</span></label><label class="check-line"><input id="dither" type="checkbox"><span>Apply TPDF dither</span></label></div>' +
      '<div class="ai-line"><input id="render-ai" type="checkbox"><label for="render-ai"><strong>Use HTDemucs for the vocal centre</strong><small>The PyTorch and Demucs runtime is included. Model weights download automatically on the first AI job if needed.</small></label></div>' +
      '<div class="action-area"><button class="primary-button" id="start-render">Render surround</button><span class="action-hint">Rendering runs in the background. You can keep exploring the workspaces.</span></div><div class="workflow-result" id="workflow-result">Ready when you are. Choose a source and output file to start.</div></div>' +
      '<aside class="target-column"><div class="section-head"><h3>Output image</h3><span id="speaker-layout-label">7.1</span></div><div class="target-readout"><span>Format</span><strong>FLAC · PCM</strong></div><div class="target-readout"><span>Sample rate</span><strong>Source rate</strong></div><div class="speaker-map" aria-label="Seven point one speaker layout"><div class="speaker rear"><span class="speaker-shape"></span><span>BL</span></div><div class="speaker center"><span class="speaker-shape"></span><span>FC</span></div><div class="speaker rear"><span class="speaker-shape"></span><span>BR</span></div><div class="speaker left"><span class="speaker-shape"></span><span>SL</span></div><div class="speaker lfe"><span class="speaker-shape"></span><span>LFE</span></div><div class="speaker right"><span class="speaker-shape"></span><span>SR</span></div><div class="speaker-frontline"></div></div><div class="target-readout"><span>Front preservation</span><strong>Bit-identical</strong></div><div class="format-note"><b>NOTE</b><span>5.1 is derived from the 7.1 render. Output channel order follows the project audio specification.</span></div></aside></div>',
    analysis: '<div class="page-intro"><div><h2>Read the stereo image</h2><p>Inspect frequency-dependent correlation, coherence and directness before choosing a render profile.</p></div><span class="page-index">STEREO ANALYSIS</span></div>' +
      '<div class="workflow-form"><div class="section-head"><h3>Analysis source</h3><span>CSV + JSON reports</span></div><div class="workflow-grid"><label class="field"><span class="field-label">Stereo source</span><span class="path-field"><input id="analysis-input" readonly placeholder="Choose an audio file"><button class="secondary-button" data-pick-input="analysis-input" type="button">Browse</button></span></label><label class="field"><span class="field-label">Report folder</span><span class="path-field"><input id="analysis-output" readonly placeholder="Choose a folder"><button class="secondary-button" data-pick-folder="analysis-output" type="button">Browse</button></span></label></div><div class="workflow-actions"><button class="primary-button" data-run="analyse">Analyze stereo</button></div><div class="workflow-result" id="workflow-result">Choose a stereo file to create a frequency report.</div></div>',
    validation: '<div class="page-intro"><div><h2>Check a rendered master</h2><p>Review channel count, alignment, clipping, routing, FLAC integrity and fold-down behavior.</p></div><span class="page-index">ACCEPTANCE</span></div>' +
      '<div class="workflow-form"><div class="section-head"><h3>Validation input</h3><span>Optional stereo reference</span></div><div class="workflow-grid"><label class="field"><span class="field-label">Rendered surround file</span><span class="path-field"><input id="validation-input" readonly placeholder="Choose a 5.1 or 7.1 file"><button class="secondary-button" data-pick-input="validation-input" type="button">Browse</button></span></label><label class="field"><span class="field-label">Stereo reference</span><span class="path-field"><input id="validation-reference" readonly placeholder="Optional comparison source"><button class="secondary-button" data-pick-input="validation-reference" type="button">Browse</button></span></label></div><div class="workflow-actions"><button class="primary-button" data-run="validate">Validate file</button></div><div class="workflow-result" id="workflow-result">Results will show each acceptance check and its measured value.</div></div>',
    benchmark: '<div class="page-intro"><div><h2>Compare render profiles</h2><p>Render the same source with selected profiles, then compare peak, surround energy and spatial correlation.</p></div><span class="page-index">PROFILE COMPARISON</span></div>' +
      '<div class="workflow-form"><div class="section-head"><h3>Benchmark setup</h3><span>Outputs are saved in the report folder</span></div><div class="workflow-grid"><label class="field"><span class="field-label">Stereo source</span><span class="path-field"><input id="benchmark-input" readonly placeholder="Choose an audio file"><button class="secondary-button" data-pick-input="benchmark-input" type="button">Browse</button></span></label><label class="field"><span class="field-label">Output layout</span><select id="benchmark-layout"><option value="7.1">7.1</option><option value="5.1">5.1</option></select></label><label class="field"><span class="field-label">Report folder</span><span class="path-field"><input id="benchmark-output" readonly placeholder="Choose a folder"><button class="secondary-button" data-pick-folder="benchmark-output" type="button">Browse</button></span></label><fieldset class="field"><legend class="field-label">Profiles</legend><label class="check-line"><input type="checkbox" name="profile" value="baseline" checked><span>Baseline</span></label><label class="check-line"><input type="checkbox" name="profile" value="adaptive" checked><span>Adaptive</span></label><label class="check-line"><input type="checkbox" name="profile" value="adaptive-ai"><span>Adaptive with HTDemucs</span></label></fieldset></div><div class="workflow-actions"><button class="primary-button" data-run="benchmark">Run comparison</button></div><div class="workflow-result" id="workflow-result">Select at least one profile and a source file.</div></div>',
    ai: '<div class="page-intro"><div><h2>Separate the mix with HTDemucs</h2><p>Evaluate vocals, drums, bass and other stems. Concerto checks alignment and reconstruction before vocal material can feed the centre channel.</p></div><span class="page-index">PYTORCH · HTDEMUCS</span></div>' +
      '<div class="workflow-form"><div class="section-head"><h3>Stem separation</h3><span class="feature-chip">Included engine</span></div><div class="workflow-grid"><label class="field"><span class="field-label">Stereo source</span><span class="path-field"><input id="ai-input" readonly placeholder="Choose an audio file"><button class="secondary-button" data-pick-input="ai-input" type="button">Browse</button></span></label><label class="field"><span class="field-label">Report folder</span><span class="path-field"><input id="ai-output" readonly placeholder="Choose a folder"><button class="secondary-button" data-pick-folder="ai-output" type="button">Browse</button></span></label></div><div class="ai-line"><span class="engine-dot"></span><label><strong>HTDemucs · PyTorch</strong><small>The AI runtime is included. Model weights download automatically on first use if they are not cached; later runs use the local model and stem caches.</small></label></div><div class="workflow-actions"><button class="primary-button" data-run="ai_eval">Separate and evaluate stems</button></div><div class="workflow-result" id="workflow-result">Acceptance results appear here after separation.</div></div>',
    routing: '<div class="page-intro"><div><h2>Verify speaker routing</h2><p>Write a labelled multichannel test file and confirm that each channel lands in the expected position.</p></div><span class="page-index">5.1 / 7.1</span></div>' +
      '<div class="workflow-form"><div class="section-head"><h3>Routing test</h3><span>One tone per channel</span></div><div class="workflow-grid"><label class="field"><span class="field-label">Output test file</span><span class="path-field"><input id="routing-output" readonly placeholder="Choose output FLAC path"><button class="secondary-button" id="routing-browse" type="button">Browse</button></span></label><label class="field"><span class="field-label">Tone duration</span><select id="routing-seconds"><option value="1">1 second</option><option value="3">3 seconds</option><option value="5">5 seconds</option></select></label></div><div class="workflow-actions"><button class="primary-button" data-run="routing_test">Create and verify tones</button></div><div class="workflow-result" id="workflow-result">The verification report lists expected and detected channel frequencies.</div></div>',
    presets: '<div class="page-intro"><div><h2>Choose a render profile</h2><p>Start with the shipped presets or save a custom TOML copy in your user configuration folder.</p></div><span class="page-index">PRESET STUDIO</span></div>' +
      '<div class="workflow-form"><div class="section-head"><h3>Preset editor</h3><span>Changes apply to new renders</span></div><div class="workflow-grid"><label class="field"><span class="field-label">Preset</span><select id="preset-select"><option value="default.toml">Default · conservative matrix</option><option value="adaptive.toml">Adaptive · signal-aware steering</option><option value="adaptive-ai.toml">Adaptive + HTDemucs centre</option></select></label><label class="field"><span class="field-label">Save as</span><input id="preset-name" value="my-adaptive.toml" autocomplete="off"></label></div><label class="field"><span class="field-label">TOML configuration</span><textarea id="preset-editor" spellcheck="false" aria-label="Preset TOML content"></textarea></label><div class="workflow-actions"><button class="secondary-button" id="preset-load">Load preset</button><button class="primary-button" id="preset-save">Save user preset</button></div><div class="workflow-result" id="workflow-result">Select a preset to view or edit its parameters.</div></div>',
    diagnostics: '<div class="page-intro"><div><h2>Engine and audio system</h2><p>Inspect the bundled DSP core, codec tools and runtime details.</p></div><span class="page-index">SYSTEM</span></div>' +
      '<div class="workflow-form"><div class="section-head"><h3>Runtime status</h3><span>Local machine</span></div><div class="workflow-grid"><div class="target-readout"><span>Application</span><strong>Tauri desktop</strong></div><div class="target-readout"><span>DSP core</span><strong id="diagnostic-core">Checking…</strong></div><div class="target-readout"><span>AI runtime</span><strong>PyTorch · HTDemucs</strong></div><div class="target-readout"><span>Codecs</span><strong>FFmpeg + libsndfile</strong></div></div><div class="workflow-actions"><button class="secondary-button" id="refresh-diagnostics">Refresh status</button><button class="primary-button" id="diagnostic-routing">Run speaker routing check</button></div><div class="workflow-result" id="workflow-result">Diagnostics are collected locally and do not upload audio or reports.</div></div>'
  };
  const titles = { render: 'Render studio', analysis: 'Stereo analysis', validation: 'Validation', benchmark: 'Benchmarks', ai: 'HTDemucs stem lab', routing: 'Speaker routing', presets: 'Preset studio', diagnostics: 'System diagnostics' };
  const state = { view: 'render', source: '', jobs: [], activeIds: new Set(), settings: {} };
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  function notify(message, isError = false) {
    const toast = document.createElement('div');
    toast.className = 'toast' + (isError ? ' error' : '');
    toast.setAttribute('role', isError ? 'alert' : 'status');
    toast.textContent = message;
    document.body.append(toast);
    window.setTimeout(() => toast.remove(), 4200);
  }

  function setView(view) {
    if (!views[view]) return;
    state.view = view;
    $('#view-title').textContent = titles[view];
    $('#view-panel').innerHTML = views[view];
    $$('.nav-item').forEach((item) => {
      const active = item.dataset.view === view;
      item.classList.toggle('active', active);
      if (active) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
    });
    wireView();
    if (view === 'diagnostics') loadDiagnostics();
  }

  function updateSource(path) {
    if (!path) return;
    state.source = path;
    const name = path.split(/[\\/]/).pop();
    const title = $('#source-name');
    if (title) {
      title.textContent = name;
      title.classList.remove('source-empty');
      $('#source-meta').textContent = 'Selected source · ' + path;
      $('#source-format').textContent = 'AUDIO SELECTED';
      $('#waveform').textContent = 'Source selected · run Analysis for a measured frequency view';
    }
    ['analysis-input', 'validation-input', 'benchmark-input', 'ai-input'].forEach((id) => {
      const field = document.getElementById(id);
      if (field && !field.value) field.value = path;
    });
  }

  async function pickFiles() {
    if (!invoke) return notify('Open Concerto from the desktop app to choose audio files.', true);
    try {
      const paths = await invoke('choose_input_files');
      if (paths && paths.length) updateSource(paths[0]);
      return paths || [];
    } catch (error) { notify(String(error), true); return []; }
  }

  async function pickFolder(inputId) {
    if (!invoke) return notify('Folder selection is available in the desktop app.', true);
    try {
      const path = await invoke('choose_output_folder');
      if (path) {
        const field = document.getElementById(inputId);
        if (field) field.value = path;
        state.settings.outputDirectory = path;
      }
    } catch (error) { notify(String(error), true); }
  }

  async function pickOutput(inputId, suggestedName) {
    if (!invoke) return notify('Output selection is available in the desktop app.', true);
    try {
      const path = await invoke('choose_output_file', { suggestedName: suggestedName || 'concerto-output.flac' });
      const field = document.getElementById(inputId);
      if (path && field) field.value = path;
    } catch (error) { notify(String(error), true); }
  }

  function resultArea() { return $('#workflow-result') || $('#source-meta'); }

  function showResult(text, isError = false) {
    const target = resultArea();
    if (!target) return;
    target.replaceChildren();
    target.classList.toggle('error-copy', isError);
    const pre = document.createElement('pre');
    pre.textContent = text;
    target.append(pre);
  }

  function addJob(id, operation) {
    const name = operation === 'ai_eval' ? 'HTDemucs separation' : operation.replace('_', ' ');
    let job = state.jobs.find((entry) => entry.id === id);
    if (!job) {
      job = { id, name, state: 'running', text: 'Starting…', startedAt: Date.now() };
      state.jobs.unshift(job);
    } else {
      job.name = name;
      job.startedAt = job.startedAt || Date.now();
    }
    if (!['completed', 'failed', 'cancelled'].includes(job.state)) state.activeIds.add(id);
    drawJobs();
    if (state.activeIds.has(id)) {
      $('#engine-dot').classList.add('busy');
      $('#dock-status').textContent = job.stage || 'Working';
    }
  }

  function updateJob(payload) {
    if (!payload || !payload.id) return;
    let job = state.jobs.find((entry) => entry.id === payload.id);
    if (!job) {
      job = { id: payload.id, name: payload.operation || 'Engine job', state: 'running', text: '' };
      state.jobs.unshift(job);
    }
    job.state = payload.state || job.state;
    job.stage = payload.stage || job.stage;
    if (Number.isInteger(payload.progress)) job.progress = payload.progress;
    job.elapsedSeconds = Math.max(0, Math.round((Date.now() - (job.startedAt || Date.now())) / 1000));
    if (payload.text) {
      job.text = payload.text;
      if (state.activeIds.has(payload.id)) showResult(payload.text, job.state === 'failed');
    }
    if (payload.state === 'completed' || payload.state === 'failed' || payload.state === 'cancelled') {
      state.activeIds.delete(payload.id);
      if (state.activeIds.size === 0) {
        $('#engine-dot').classList.remove('busy');
        $('#dock-status').textContent = payload.state === 'completed' ? 'Finished' : payload.state === 'failed' ? 'Needs attention' : 'Ready';
      }
      if (payload.state === 'failed') notify(payload.text || 'The engine could not complete this job.', true);
      else if (payload.state === 'completed') notify('Job finished. ' + (payload.text || '')); 
    } else if (payload.state === 'running') {
      const progress = Number.isInteger(payload.progress) ? ' · ' + payload.progress + '%' : '';
      $('#dock-status').textContent = (payload.stage || 'Working') + progress;
    }
    drawJobs();
  }

  function drawJobs() {
    const list = $('#activity-list');
    const count = $('#queue-count');
    if (!list || !count) return;
    count.textContent = String(state.jobs.length);
    list.replaceChildren();
    if (!state.jobs.length) {
      const empty = document.createElement('p');
      empty.className = 'activity-empty';
      empty.textContent = 'Choose a source to start a render or analysis.';
      list.append(empty);
      return;
    }
    state.jobs.slice(0, 10).forEach((job) => {
      const item = document.createElement('div');
      item.className = 'activity-item ' + job.state;
      const stateLabel = document.createElement('span');
      stateLabel.className = 'job-state';
      stateLabel.textContent = job.state;
      const copy = document.createElement('div');
      copy.className = 'job-copy';
      const name = document.createElement('span');
      name.className = 'job-name';
      name.textContent = job.name;
      const meta = document.createElement('span');
      meta.className = 'job-meta';
      meta.textContent = [job.stage || job.state, job.progress == null ? '' : job.progress + '%', job.elapsedSeconds == null ? '' : job.elapsedSeconds + 's'].filter(Boolean).join(' · ');
      copy.append(name, meta);
      item.append(stateLabel, copy);
      if (job.state === 'running' && Number.isInteger(job.progress)) {
        const progress = document.createElement('progress');
        progress.className = 'job-progress';
        progress.max = 100;
        progress.value = job.progress;
        progress.setAttribute('aria-label', job.name + ' progress');
        copy.append(progress);
      }
      if (job.state === 'running') {
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.textContent = '×';
        cancel.setAttribute('aria-label', 'Cancel ' + job.name);
        cancel.addEventListener('click', () => cancelJob(job.id));
        item.append(cancel);
      } else {
        const close = document.createElement('button');
        close.type = 'button';
        close.textContent = '×';
        close.setAttribute('aria-label', 'Remove ' + job.name + ' from activity');
        close.addEventListener('click', () => { state.jobs = state.jobs.filter((entry) => entry.id !== job.id); drawJobs(); });
        item.append(close);
      }
      list.append(item);
    });
  }

  async function startJob(request) {
    if (!invoke) return notify('Engine commands are available from the Tauri desktop app.', true);
    try {
      const id = await invoke('start_job', { request });
      addJob(id, request.operation);
      return id;
    } catch (error) { notify(String(error), true); return null; }
  }

  async function cancelJob(id) {
    if (!invoke) return;
    try { await invoke('cancel_job', { jobId: id }); }
    catch (error) { notify(String(error), true); }
  }

  function wireView() {
    const sourceButton = $('#choose-source');
    if (sourceButton) sourceButton.addEventListener('click', pickFiles);
    $$('[data-pick-input]').forEach((button) => button.addEventListener('click', async () => {
      const paths = await pickFiles();
      const target = document.getElementById(button.dataset.pickInput);
      if (target && paths[0]) target.value = paths[0];
    }));
    $$('[data-pick-folder]').forEach((button) => button.addEventListener('click', () => pickFolder(button.dataset.pickFolder)));
    const renderBrowse = $('#choose-render-output');
    if (renderBrowse) renderBrowse.addEventListener('click', () => {
      const stem = state.source ? state.source.split(/[\\/]/).pop().replace(/\.[^.]+$/, '') : 'concerto-master';
      const layout = $('#layout').value.replace('.', '');
      pickOutput('render-output', stem + '_' + layout + '.flac');
    });
    const layout = $('#layout');
    if (layout) layout.addEventListener('change', () => { $('#speaker-layout-label').textContent = layout.value; });
    const render = $('#start-render');
    if (render) render.addEventListener('click', async () => {
      if (!state.source) return notify('Choose a stereo source first.', true);
      const output = $('#render-output').value;
      if (!output) return notify('Choose an output FLAC path.', true);
      if ($('#render-ai').checked && $('#streaming').checked) return notify('HTDemucs uses in-memory processing. Turn off streaming to use AI.', true);
      await startJob({ operation: 'render', input: state.source, output, layout: $('#layout').value, mode: $('#mode').value, config: value('render-preset') || 'adaptive.toml', ai: $('#render-ai').checked, stream: $('#streaming').checked, dither: $('#dither').checked, bitDepth: Number($('#bit-depth').value) });
    });
    $$('[data-run]').forEach((button) => button.addEventListener('click', () => runWorkflow(button.dataset.run)));
    const routingBrowse = $('#routing-browse');
    if (routingBrowse) routingBrowse.addEventListener('click', () => pickOutput('routing-output', 'routing-test.flac'));
    const diagnosticRouting = $('#diagnostic-routing');
    if (diagnosticRouting) diagnosticRouting.addEventListener('click', async () => {
      if (!invoke) return;
      const output = await invoke('choose_output_file', { suggestedName: 'routing-test.flac' });
      if (output) await startJob({ operation: 'routing_test', output, seconds: 1 });
    });
    const refresh = $('#refresh-diagnostics');
    if (refresh) refresh.addEventListener('click', loadDiagnostics);
    const loadPresetButton = $('#preset-load');
    if (loadPresetButton) loadPresetButton.addEventListener('click', () => loadPresetIntoEditor());
    const presetSelect = $('#preset-select');
    if (presetSelect) presetSelect.addEventListener('change', () => loadPresetIntoEditor());
    const savePresetButton = $('#preset-save');
    if (savePresetButton) savePresetButton.addEventListener('click', saveUserPreset);
    if ($('#preset-select')) loadPresetOptions($('#preset-select'));
    if ($('#render-preset')) loadPresetOptions($('#render-preset'));
    const settingsOutput = $('#settings-output');
    if (settingsOutput && state.settings.outputDirectory) settingsOutput.value = state.settings.outputDirectory;
  }

  function value(id) { const field = document.getElementById(id); return field ? field.value.trim() : ''; }
  async function runWorkflow(operation) {
    let request = { operation };
    if (operation === 'analyse') {
      const input = value('analysis-input') || state.source;
      const outputDir = value('analysis-output') || state.settings.outputDirectory;
      if (!input || !outputDir) return notify('Choose an input file and report folder.', true);
      request = { operation, input, outputDir };
    } else if (operation === 'validate') {
      const input = value('validation-input');
      if (!input) return notify('Choose a rendered file to validate.', true);
      request = { operation, input, reference: value('validation-reference') || null };
    } else if (operation === 'benchmark') {
      const input = value('benchmark-input') || state.source;
      const outputDir = value('benchmark-output') || state.settings.outputDirectory;
      const profiles = $$('input[name="profile"]:checked').map((entry) => entry.value);
      if (!input || !outputDir || !profiles.length) return notify('Choose a source, report folder and at least one profile.', true);
      request = { operation, input, outputDir, profiles, layout: value('benchmark-layout') || '7.1' };
    } else if (operation === 'ai_eval') {
      const input = value('ai-input') || state.source;
      const outputDir = value('ai-output') || state.settings.outputDirectory;
      if (!input || !outputDir) return notify('Choose a source file and report folder.', true);
      request = { operation, input, outputDir };
    } else if (operation === 'routing_test') {
      const output = value('routing-output');
      if (!output) return notify('Choose where to save the routing test FLAC.', true);
      request = { operation, output, seconds: Number(value('routing-seconds') || 1) };
    }
    await startJob(request);
  }

  async function loadDiagnostics() {
    if (!invoke) return;
    try {
      const info = await invoke('get_runtime_status');
      const core = $('#diagnostic-core');
      if (core) core.textContent = info.nativeCore ? 'Available · C++20' : 'Python fallback';
      const label = $('#native-label');
      if (label) label.textContent = info.nativeCore ? 'C++ DSP core' : 'DSP fallback';
      const result = $('#workflow-result');
      if (result) result.textContent = 'Engine ' + info.engine + ' · FFmpeg ' + (info.ffmpeg ? 'available' : 'not found') + ' · HTDemucs ' + (info.aiRuntime ? 'ready' : 'runtime missing');
    } catch (error) { notify(String(error), true); }
  }

  async function loadPresetOptions(select) {
    if (!invoke || !select) return;
    const selected = select.value;
    try {
      const names = await invoke('list_presets');
      select.replaceChildren();
      names.forEach((name) => {
        const option = document.createElement('option');
        option.value = name;
        option.textContent = name.replace(/\.toml$/i, '').replaceAll('-', ' ');
        select.append(option);
      });
      if (names.includes(selected)) select.value = selected;
    } catch (error) { notify(String(error), true); }
  }

  async function loadPresetIntoEditor() {
    if (!invoke) return;
    const name = value('preset-select');
    if (!name) return;
    try {
      const text = await invoke('read_preset', { name });
      $('#preset-editor').value = text;
      showResult('Loaded ' + name + '. Save changes as a user preset to keep the shipped profile intact.');
    } catch (error) { notify(String(error), true); }
  }

  async function saveUserPreset() {
    if (!invoke) return;
    const name = value('preset-name');
    const contents = $('#preset-editor').value;
    if (!name || !contents.trim()) return notify('Enter a preset filename and TOML content.', true);
    try {
      const path = await invoke('save_preset', { name, contents });
      await loadPresetOptions($('#preset-select'));
      $('#preset-select').value = name;
      notify('Preset saved: ' + path);
      showResult('Saved a user preset at ' + path);
    } catch (error) { notify(String(error), true); }
  }

  async function loadSettings() {
    if (!invoke) return;
    try {
      state.settings = await invoke('load_settings');
      if (state.settings.outputDirectory) $('#settings-output').value = state.settings.outputDirectory;
    } catch { state.settings = {}; }
  }

  function setup() {
    $$('.nav-item').forEach((item) => item.addEventListener('click', () => setView(item.dataset.view)));
    $('#settings-button').addEventListener('click', () => $('#settings-dialog').showModal());
    $('#settings-browse').addEventListener('click', () => pickFolder('settings-output'));
    $('#save-settings').addEventListener('click', async () => {
      if (invoke) {
        try {
          state.settings.outputDirectory = $('#settings-output').value;
          await invoke('save_settings', { settings: state.settings });
          notify('Settings saved.');
        } catch (error) { notify(String(error), true); }
      }
    });
    $('#clear-activity').addEventListener('click', () => { state.jobs = state.jobs.filter((job) => job.state === 'running'); drawJobs(); });
    setView('render');
    drawJobs();
    if (listen) listen('concerto://job', (event) => updateJob(event.payload)).catch((error) => notify(String(error), true));
    loadSettings();
    if (invoke) {
      invoke('get_runtime_status').then((info) => {
        $('#engine-label').textContent = info.engineReady ? 'Engine ready' : 'Engine starts on demand';
        $('#native-label').textContent = info.nativeCore ? 'C++ DSP core' : 'DSP fallback';
      }).catch(() => { $('#engine-label').textContent = 'Engine status unavailable'; });
    } else {
      $('#engine-label').textContent = 'Open desktop build';
      $('#native-label').textContent = 'Tauri preview';
    }
  }

  setup();
})();
