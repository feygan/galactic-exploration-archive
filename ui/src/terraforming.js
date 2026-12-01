import { escapeText as escape, icon } from './views.js';

const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 3 });
const colonyCostFormat = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 4 });
const pressure = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 10, useGrouping: false });
const gameCalendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });
const atmosphereChoices = [
  { id: 'fastest', label: 'Fastest' },
  { id: 'preserve-native', label: 'Preserve native mix' },
  { id: 'distinctive', label: 'Distinctive mix' },
];
const defaultFields = { targetCost: '0', targetHydro: '', installations: '', orbitalModules: '', atmospherePreference: 'fastest' };
const idFields = ['systemId', 'starId', 'bodyId'];

function amount(value, unit = '') {
  return Number.isFinite(value) ? number.format(value) + unit : 'Unavailable';
}

function atm(value) {
  return Number.isFinite(value) ? pressure.format(value) + ' atm' : '—';
}

function dateLabel(value, years = 0) {
  if (!value || !Number.isFinite(years)) return '';
  const date = new Date(value);
  date.setUTCDate(date.getUTCDate() + Math.ceil(years * 365));
  return Number.isNaN(date.getTime()) ? '' : gameCalendar.format(date);
}

function optionsMarkup(options, current, empty) {
  return (empty == null ? '' : `<option value="">${escape(empty)}</option>`) + options.map(item =>
    `<option value="${escape(item.id)}" ${String(item.id) === String(current) ? 'selected' : ''}>${escape(item.label)}</option>`).join('');
}

function scopeField(name, label, items, current, disabled, placeholder) {
  const options = items.map(item => ({ id: item[name], label: item.name }));
  return `<label class="form-field"><span>${label}</span><select data-terraform-scope="${name}" ${disabled ? 'disabled' : ''}>
    ${optionsMarkup(options, current, placeholder)}</select></label>`;
}

function numericField(name, label, value, min, max, { placeholder = '', step = 'any', required = false } = {}) {
  return `<label class="form-field"><span>${label}</span><input type="number" data-terraform-field="${name}" name="${name}"
    value="${escape(value)}" min="${min}" max="${max}" step="${step}" placeholder="${escape(placeholder)}" ${required ? 'required' : ''}></label>`;
}

function creativeField(name, label, options, value, fallback) {
  if (!options?.length) return '';
  const selected = options.some(item => item.id === value) ? value : fallback;
  return `<label class="form-field"><span>${label}</span><select name="${name}" data-terraform-creative-field>${optionsMarkup(options, selected)}</select></label>`;
}

function availableProvider(creative) {
  const providers = [{ id: 'local', label: 'Offline writing' }];
  if (creative.providers?.openai?.available && creative.providers.openai.textModel) {
    providers.push({ id: 'openai', label: 'OpenAI · ' + creative.providers.openai.textModel });
  }
  return providers;
}

function forecastRows(current, projected) {
  const rows = [
    ['Colony cost at current orbit position', 'currentColonyCost'], ['Colony cost across the orbit', 'colonyCost'],
    ['Water coverage', 'hydroPercent', '%'], ['Water phase', 'hydrosphereType'],
    ['Temperature', 'temperatureC', ' °C'], ['Atmospheric pressure', 'atmosphereAtm', ' atm'],
    ['Planetary surface capacity', 'populationCapacityMillions', ' million'],
    ['Population supported by infrastructure', 'supportedPopulationMillions', ' million'],
  ];
  const display = (value, unit) => typeof value === 'string' ? escape(value) : amount(value, unit);
  return rows.map(([label, key, unit]) => `<tr><th scope="row">${label}</th>
    <td>${display(current?.[key], unit)}</td><td>${display(projected?.[key], unit)}</td></tr>`).join('');
}

function gasTable(gases) {
  return Array.isArray(gases) && gases.length ? `<ul class="terraform-gas-list">${gases.map(gas =>
    `<li><span>${escape(gas.name)}${gas.frozenOut ? ' · Frozen' : ''}</span><strong>${atm(gas.partialPressureAtm)}</strong></li>`).join('')}</ul>` :
    '<p>No gas pressures shown.</p>';
}

function planTable(steps, date) {
  if (!steps?.length) return '';
  return `<div class="terraform-table-wrap"><table class="terraform-table terraform-step-table">
    <caption>Orders to enter in Aurora</caption>
    <thead><tr><th scope="col">Step</th><th scope="col">Gas and action</th><th scope="col">Maximum Atm or checkpoint</th>
    <th scope="col">Elapsed</th><th scope="col">Expected colony cost</th><th scope="col">Water coverage</th></tr></thead>
    <tbody>${steps.map((step, index) => {
      const action = { add: 'Add', remove: 'Remove', wait: 'Wait' }[step.action] || 'Review';
      const checkpoint = Number.isFinite(step.switchHydroPercent) ?
        `<small>Switch at ${amount(step.switchHydroPercent, '%')} water${Number.isFinite(step.switchWaterVapourAtm) ?
          ' and ' + atm(step.switchWaterVapourAtm) + ' water vapour' : ''}.</small>` :
        step.stopCondition ? `<small>${escape(step.stopCondition)}</small>` : '';
      const ending = dateLabel(step.finishDate) || dateLabel(date, step.cumulativeYears);
      return `<tr><th scope="row">${index + 1}</th><td><strong>${action}</strong>${step.gas ? ` <span>${escape(step.gas)}</span>` : ''}</td>
        <td>${atm(step.targetAtm)}${checkpoint}</td><td>${amount(step.years, ' years')}${ending ? `<small>${escape(ending)}</small>` : ''}</td>
        <td>${amount(step.projected?.colonyCost)}</td><td>${amount(step.projected?.hydroPercent, '%')}</td></tr>`;
    }).join('')}</tbody></table></div>`;
}

function planMarkup(result, changed) {
  if (!result?.plan) return '';
  const { plan, gameDate, bodyName } = result;
  const ready = plan.status === 'ready' && plan.reached !== false;
  const unavailable = plan.status === 'unavailable';
  const headline = unavailable ? 'Forecast unavailable' : ready ? 'Recommended plan' : 'Closest modelled plan';
  const ending = dateLabel(plan.finishDate) || dateLabel(gameDate, plan.years);
  const notes = [...(Array.isArray(plan.assumptions) ? plan.assumptions : []), ...(Array.isArray(plan.warnings) ? plan.warnings : [])];
  const alternatives = Array.isArray(plan.alternatives) ? plan.alternatives : [];
  const alternativeRows = alternatives.map(item => `<li><span>${escape(item.route)}</span>
    <strong>${amount(item.years, ' years')}${item.reached === false ? ' · Targets unmet' : ''}</strong></li>`).join('');
  return `<section class="widget terraform-plan" aria-labelledby="terraform-plan-heading">
    <div class="terraform-plan-title"><div><h2 id="terraform-plan-heading" tabindex="-1">${headline}</h2>
    <p>${escape([bodyName, plan.route].filter(Boolean).join(' · '))}</p></div>
    ${Number.isFinite(plan.years) ? `<div class="terraform-duration"><strong>${amount(plan.years, ' years')}</strong>
      ${ending ? `<span>Estimated finish ${escape(ending)}</span>` : ''}</div>` : ''}</div>
    ${changed ? '<p class="terraform-feedback" role="status">Inputs changed. Calculate again to update this plan.</p>' : ''}
    ${plan.details ? `<p class="terraform-plan-detail">${escape(plan.details)}</p>` : ''}
    ${plan.current || plan.projected ? `<div class="terraform-table-wrap"><table class="terraform-table">
      <caption>Environmental and population forecast</caption>
      <thead><tr><th scope="col">Measure</th><th scope="col">Current estimate</th><th scope="col">Projected</th></tr></thead>
      <tbody>${forecastRows(plan.current, plan.projected)}</tbody></table></div>` : ''}
    ${plan.target?.hydroAutomatic && Number.isFinite(plan.target?.hydroPercent) ?
      `<p>Automatic water target <strong>${amount(plan.target.hydroPercent, '%')}</strong></p>` : ''}
    ${plan.projected?.limitingFactor ? `<p>Projected limiting factor <strong>${escape(plan.projected.limitingFactor)}</strong></p>` : ''}
    ${Number.isFinite(plan.effectiveRateAtmPerYear) ? `<p>Modelled terraforming output <strong>${atm(plan.effectiveRateAtmPerYear)} per year</strong></p>` : ''}
    ${planTable(plan.steps, gameDate)}
    ${plan.current?.gases?.length || plan.projected?.gases?.length ? `<details>
      <summary>Atmospheric gas breakdown</summary><div class="terraform-grid-two"><div><h3>Current gases</h3>${gasTable(plan.current?.gases)}</div>
      <div><h3>Projected gases</h3>${gasTable(plan.projected?.gases)}</div></div></details>` : ''}
    ${alternativeRows ? `<details><summary>Other evaluated routes</summary><ul class="terraform-gas-list">${alternativeRows}</ul></details>` : ''}
    ${notes.length ? `<details><summary>Forecast assumptions and limits</summary><ul class="terraform-notes">
      ${notes.map(note => `<li>${escape(note)}</li>`).join('')}</ul></details>` : ''}
  </section>`;
}

function feedbackMarkup(message, error) {
  return message ? `<p class="terraform-feedback ${error ? 'terraform-error' : ''}" role="${error ? 'alert' : 'status'}">${escape(message)}</p>` : '';
}

export function createTerraformingView({ request, onOpenReport, onOpenArtwork }) {
  let root, revision, campaignKey, listeners;
  let scope = {};
  let data, result, signature, savedReport, selectedArtwork;
  let fields = { ...defaultFields };
  let creativeFields = {};
  let lore = false;
  let busy = '';
  let notice = '', failed = false;
  let sequence = 0;
  let capabilityOpen = false;

  function input() {
    return {
      bodyId: data?.body?.bodyId, targetCost: Number(fields.targetCost),
      ...(fields.targetHydro === '' ? {} : { targetHydro: Number(fields.targetHydro) }),
      atmospherePreference: lore ? fields.atmospherePreference : 'fastest',
      ...(fields.installations === '' ? {} : { installations: Number(fields.installations) }),
      ...(fields.orbitalModules === '' ? {} : { orbitalModules: Number(fields.orbitalModules) }),
    };
  }

  function currentResult() {
    return !!result && signature === JSON.stringify(input());
  }

  function canPublish() {
    return currentResult() && result.plan?.status !== 'unavailable';
  }

  function artisticPanel() {
    if (!lore || !data?.body) return '';
    const creative = data.creative || {};
    const available = availableProvider(creative);
    const activeProvider = available.some(item => item.id === creativeFields.provider) ? creativeFields.provider : 'local';
    const lock = busy || !canPublish() ? 'disabled' : '';
    const writing = creativeFields.provider === 'openai' ?
      '<p class="terraform-form-note">OpenAI receives the projected plan to write the engineering recommendation.</p>' : '';
    const saved = savedReport?.bodyId === data.body.bodyId ? savedReport : null;
    return `<section class="widget terraform-creative" data-terraform-creative aria-labelledby="terraform-creative-heading">
      <header class="widget-header">${icon('reports', 19)}<h2 id="terraform-creative-heading">Engineering reports and artwork</h2></header>
      <form data-terraform-report-form><fieldset ${busy ? 'disabled' : ''}><div class="terraform-grid-two">
        ${creativeField('voice', 'Narrator', creative.voices, creativeFields.voice, creative.defaultVoice)}
        ${creativeField('provider', 'Writing method', available, activeProvider, 'local')}
        ${creativeField('reportTheme', 'Report theme', creative.reportThemes, creativeFields.reportTheme, creative.defaultReportTheme)}
        ${creativeField('reportStyle', 'Report style', creative.reportStyles, creativeFields.reportStyle, creative.defaultReportStyle)}
      </div></fieldset>${writing}
      ${!canPublish() ? '<p class="terraform-form-note">Calculate a plan to create its report or artwork.</p>' : ''}
      ${selectedArtwork ? '<p class="terraform-form-note">The selected artwork from the gallery will illustrate the report.</p>' : ''}
      <div class="terraform-actions">
        <button type="submit" class="button button-primary" data-terraform-report ${lock}>${icon('reports', 16)}
          <span>${busy === 'report' ? 'Writing report…' : 'Create engineering report'}</span></button>
        <button type="button" class="button" data-terraform-artwork ${lock}>${icon('image', 16)}<span>Terraforming artwork</span></button>
        ${saved ? '<button type="button" class="button button-text" data-terraform-open-report>Open saved report</button>' : ''}
      </div></form>
    </section>`;
  }

  function redrawResults() {
    if (!root) return;
    root.querySelector('[data-terraform-results]').innerHTML = planMarkup(result, !currentResult()) + artisticPanel();
  }

  function draw() {
    if (!root) return;
    const body = data?.body;
    const currentOrder = body?.activeOrder;
    const order = currentOrder?.gas ? `<p class="terraform-form-note">Current order <strong>${escape([
      ({ remove: 'Remove', add: 'Add' })[currentOrder.action], currentOrder.gas,
      Number.isFinite(currentOrder.targetAtm) && currentOrder.targetAtm > 0 ? 'to ' + atm(currentOrder.targetAtm) : '',
    ].filter(Boolean).join(' '))}</strong></p>` : '';
    const savedCost = Number.isFinite(body?.colonyCost) && body.colonyCost >= 0 ?
      `<p class="terraform-form-note">Colony cost in save <strong>${colonyCostFormat.format(body.colonyCost)}</strong></p>` : '';
    const synced = dateLabel(data?.gameDate);
    root.innerHTML = `<div class="terraform-page">
      <section class="widget terraform-controls" aria-labelledby="terraform-choose-heading">
        <header class="widget-header">${icon('terraforming', 20)}<h2 id="terraform-choose-heading">Choose a world</h2></header>
        <div class="terraform-scope-fields">
          ${scopeField('systemId', 'System', data?.systems || [], scope.systemId, busy, 'Choose a system')}
          ${scopeField('starId', 'Star', data?.stars || [], scope.starId, busy || !scope.systemId, 'Choose a star')}
          ${scopeField('bodyId', 'Body', data?.bodies || [], scope.bodyId, busy || !data?.bodies?.length, 'Choose a body')}
        </div>
        ${!data && failed ? '<button type="button" class="button" data-terraform-retry>Try again</button>' : ''}
        ${data?.syncRequired ? '<p class="terraform-form-note">Sync to read the terraforming data from your Aurora save.</p>' : ''}
        ${body ? `<div class="terraform-body-meta"><strong>${escape(body.name)}</strong>
          <span>${escape([body.speciesName || data.speciesName, synced].filter(Boolean).join(' · '))}</span></div>${savedCost}${order}` : ''}
        ${busy === 'loading' ? '<p role="status" class="terraform-form-note">Reading the synced world data.</p>' : ''}
        <form data-terraform-form>
          <fieldset ${busy || !body || data.syncRequired ? 'disabled' : ''}><div class="terraform-grid-two">
            ${numericField('targetCost', 'Maximum colony cost', fields.targetCost, 0, 100, { required: true })}
            ${numericField('targetHydro', 'Target water coverage (%)', fields.targetHydro, 0, 100, { placeholder: 'Automatic' })}
          </div>
          <details data-terraform-capacity ${capabilityOpen ? 'open' : ''}>
            <summary>Terraforming capacity</summary>
            <div class="terraform-grid-two">
              ${numericField('installations', 'Ground installations', fields.installations, 0, 1000000, { step: '1',
                placeholder: Number.isFinite(body?.installations) ? String(body.installations) : 'Use synced capacity' })}
              ${numericField('orbitalModules', 'Orbital modules', fields.orbitalModules, 0, 1000000, { step: '1',
                placeholder: Number.isFinite(body?.orbitalModules) ? String(body.orbitalModules) : 'Use synced capacity' })}
            </div><p class="terraform-form-note">Leave either field empty to use the last synced value.</p>
          </details></fieldset>
          <div class="terraform-actions"><button type="submit" class="button button-primary" data-terraform-calculate
            ${busy || !body || data.syncRequired ? 'disabled' : ''}>${icon('terraforming', 16)}
            <span>${busy === 'plan' ? 'Calculating…' : 'Calculate plan'}</span></button>
            <label class="check-line"><input type="checkbox" data-terraform-lore ${lore ? 'checked' : ''} ${busy ? 'disabled' : ''}>
              Enable lore, reports and artwork</label></div>
          ${lore ? `<label class="form-field terraform-preference"><span>Atmosphere preference</span>
            <select name="atmospherePreference" data-terraform-field="atmospherePreference" ${busy ? 'disabled' : ''}>
              ${optionsMarkup(atmosphereChoices, fields.atmospherePreference)}</select></label>` : ''}
        </form>
      </section>
      <div data-terraform-notice>${feedbackMarkup(notice, failed)}</div>
      <div class="terraform-results" data-terraform-results></div>
    </div>`;
    redrawResults();
  }

  async function load(next, recalculate = false) {
    const attempt = ++sequence;
    scope = next;
    busy = 'loading';
    notice = '';
    failed = false;
    draw();
    try {
      const update = await request('terraforming', next);
      if (!root || attempt !== sequence) return;
      if (data?.body?.bodyId !== update.body?.bodyId) {
        savedReport = selectedArtwork = null;
        fields.installations = fields.orbitalModules = '';
      }
      data = update;
      scope = { systemId: update.systemId ?? next.systemId, starId: update.starId ?? next.starId, bodyId: update.body?.bodyId };
      busy = '';
      draw();
      if (recalculate && data.body && !data.syncRequired) void calculate(false);
    } catch (problem) {
      if (!root || attempt !== sequence) return;
      data = null;
      busy = '';
      notice = problem?.message || 'Unable to load the terraforming data.';
      failed = true;
      draw();
    }
  }

  async function calculate(focus = true) {
    if (busy || !data?.body || data.syncRequired) return;
    const scenario = input();
    const attempt = ++sequence;
    busy = 'plan';
    notice = '';
    failed = false;
    draw();
    try {
      const update = await request('calculateTerraforming', scenario);
      if (!root || attempt !== sequence) return;
      result = update;
      signature = JSON.stringify(scenario);
    } catch (problem) {
      if (!root || attempt !== sequence) return;
      notice = problem?.message || 'The plan could not be calculated.';
      failed = true;
    }
    busy = '';
    draw();
    if (focus) root.querySelector('#terraform-plan-heading')?.focus();
  }

  async function generateReport(form) {
    if (busy || !lore || !canPublish()) return;
    const report = Object.fromEntries(new FormData(form));
    const scenario = result.scenario || input();
    const attempt = ++sequence;
    busy = 'report';
    notice = '';
    failed = false;
    draw();
    try {
      const update = await request('createTerraformingReport', {
        ...scenario, ...report, loreEnabled: true, ...(selectedArtwork ? { artworkId: selectedArtwork } : {}),
      });
      if (!root || attempt !== sequence) return;
      savedReport = update;
      notice = 'Engineering report saved in the body dossier.';
    } catch (problem) {
      if (!root || attempt !== sequence) return;
      notice = problem?.message || 'The engineering report could not be created.';
      failed = true;
    }
    busy = '';
    draw();
    if (!failed) root.querySelector('[data-terraform-open-report]')?.focus();
  }

  function select(event) {
    const control = event.target;
    if (control.matches('[data-terraform-lore]')) {
      lore = control.checked;
      draw();
      root.querySelector('[data-terraform-lore]')?.focus();
      return;
    }
    const index = idFields.indexOf(control.dataset.terraformScope);
    if (index === -1) return;
    result = savedReport = selectedArtwork = null;
    fields.installations = fields.orbitalModules = '';
    const next = Object.fromEntries(idFields.slice(0, index).map(key => [key, scope[key]]));
    if (control.value !== '') next[idFields[index]] = Number(control.value);
    void load(next);
  }

  function edit(event) {
    const control = event.target;
    if (control.matches('[data-terraform-field]')) {
      fields[control.name] = control.value;
      if (result) redrawResults();
    }
    if (control.matches('[data-terraform-creative-field]')) {
      creativeFields[control.name] = control.value;
      if (control.name === 'provider') {
        redrawResults();
        root.querySelector('[data-terraform-creative-field][name="provider"]')?.focus();
      }
    }
  }

  function click(event) {
    if (event.target.closest('[data-terraform-retry]') && !busy) void load(scope);
    if (!lore || busy) return;
    if (event.target.closest('[data-terraform-artwork]') && canPublish()) {
      onOpenArtwork?.('terraforming', data.body.bodyId, { scenario: result.scenario || input() });
    }
    if (event.target.closest('[data-terraform-open-report]') && savedReport?.savedReportId) {
      onOpenReport?.(savedReport.systemId, savedReport.bodyId, savedReport.savedReportId);
    }
  }

  function submit(event) {
    if (event.target.matches('[data-terraform-form]')) {
      event.preventDefault();
      void calculate();
    }
    if (event.target.matches('[data-terraform-report-form]')) {
      event.preventDefault();
      void generateReport(event.target);
    }
  }

  function mount(element, { revision: nextRevision, campaignKey: nextCampaign, start } = {}) {
    const changedCampaign = campaignKey !== nextCampaign;
    const changedRevision = revision !== nextRevision;
    if (root === element && !start && !changedRevision && !changedCampaign) return;
    if (root !== element) {
      unmount();
      root = element;
      listeners = new AbortController();
      const events = { signal: listeners.signal };
      root.addEventListener('input', edit, events);
      root.addEventListener('change', select, events);
      root.addEventListener('submit', submit, events);
      root.addEventListener('click', click, events);
      root.addEventListener('toggle', event => {
        if (event.target.matches('[data-terraform-capacity]')) capabilityOpen = event.target.open;
      }, { capture: true, signal: listeners.signal });
    }
    if (changedCampaign) {
      scope = {};
      data = result = savedReport = selectedArtwork = null;
      fields = { ...defaultFields };
      creativeFields = {};
      lore = capabilityOpen = false;
    }
    const recalculate = changedRevision && !changedCampaign && !start && currentResult();
    revision = nextRevision;
    campaignKey = nextCampaign;
    if (start && start.bodyId !== scope.bodyId) {
      result = savedReport = selectedArtwork = null;
      fields.installations = fields.orbitalModules = '';
    }
    if (changedRevision) result = null;
    if (start || !data || changedRevision || changedCampaign) void load(start || scope, recalculate);
    else draw();
  }

  function unmount() {
    listeners?.abort();
    sequence++;
    root = null;
    busy = '';
  }

  function useArtwork(bodyId, artworkId) {
    if (lore && currentResult() && bodyId === data?.body?.bodyId) selectedArtwork = artworkId;
  }

  return { mount, unmount, useArtwork };
}
