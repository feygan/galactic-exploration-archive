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
const orbitChoices = [
  { id: 'whole-orbit', label: 'Whole orbit (highest colony cost)' },
  { id: 'periapsis', label: 'Nearest point (periapsis)' },
  { id: 'apoapsis', label: 'Farthest point (apoapsis)' },
  { id: 'midpoint', label: 'Midpoint in orbital distance' },
  { id: 'best-habitability', label: 'Best orbital compromise' },
];
const defaultFields = {
  targetCost: '0', targetHydro: '', targetTemperatureC: '', orbitMode: 'whole-orbit',
  installations: '', orbitalModules: '', atmospherePreference: 'fastest',
};
const idFields = ['systemId', 'starId', 'bodyId'];

function amount(value, unit = '') {
  return Number.isFinite(value) ? number.format(value) + unit : 'Unavailable';
}

function atm(value) {
  return Number.isFinite(value) ? pressure.format(value) + ' atm' : '—';
}

function maximumAtm(value) {
  return value === 0 ? '0 atm (no automatic stop)' : atm(value);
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
  const options = items.map(item => ({
    id: item[name], label: name === 'bodyId' ? `${item.name} · CC ${bodyColonyCost(item)}` : item.name,
  }));
  return `<label class="form-field"><span>${label}</span><select data-terraform-scope="${name}" ${disabled ? 'disabled' : ''}>
    ${optionsMarkup(options, current, placeholder)}</select></label>`;
}

function bodyColonyCost(body) {
  if (body.colonyCostStatus === 'not-terraformable') return 'N/A';
  if (!Number.isFinite(body.colonyCost) || body.colonyCost < 0) return 'unknown';
  const prefix = body.colonyCostStatus === 'estimated' ? '≈' : '';
  return prefix + colonyCostFormat.format(body.colonyCost);
}

function selectedBodyCost(body) {
  if (!body) return '';
  const label = body.colonyCostStatus === 'estimated' ? 'Estimated colony cost' :
    body.colonyCostStatus === 'known' ? 'Colony cost in save' : 'Colony cost';
  return `<p class="terraform-form-note">${label} <strong>${escape(bodyColonyCost(body))}</strong>${
    body.colonyCostReason ? ` · ${escape(body.colonyCostReason)}` : ''}</p>`;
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

function forecastRows(current, projected, atPoint, mode) {
  const fixedPoint = atPoint && ['periapsis', 'apoapsis', 'midpoint'].includes(mode);
  const rows = [
    ['Colony cost at orbital position', 'currentColonyCost', '', 'pointColonyCost'],
    ['Highest colony cost across the orbit', 'wholeOrbitColonyCost'],
    ['Water coverage', 'hydroPercent', '%', 'pointHydroPercent'],
    ['Water phase', 'hydrosphereType', '', 'pointHydrosphereType'],
    ['Temperature', 'temperatureC', ' °C', 'pointTemperatureC'],
    ['Atmospheric pressure', 'atmosphereAtm', ' atm', 'pointAtmosphereAtm'],
    ['Planetary surface capacity', 'populationCapacityMillions', ' million'],
    ['Population supported by infrastructure', 'supportedPopulationMillions', ' million'],
  ];
  const display = (value, unit) => typeof value === 'string' ? escape(value) : amount(value, unit);
  const value = (metrics, key) => key === 'wholeOrbitColonyCost' && !atPoint && !Object.hasOwn(metrics ?? {}, key) ?
    metrics?.colonyCost : metrics?.[key];
  return rows.map(([label, key, unit, pointKey]) => {
    const supportAtPoint = fixedPoint && key === 'supportedPopulationMillions';
    const currentValue = supportAtPoint ? '—' : display(value(current, key), unit);
    const startKey = supportAtPoint ? key : pointKey;
    const startValue = startKey ? display(current?.[startKey], unit) : '—';
    const projectedKey = atPoint && pointKey ? pointKey : key;
    const projectedCell = projected ? `<td>${display(value(projected, projectedKey), unit)}</td>` : '';
    return `<tr><th scope="row">${label}</th><td>${currentValue}</td>${atPoint ? `<td>${startValue}</td>` : ''}${projectedCell}</tr>`;
  }).join('');
}

function hasProjection(plan) {
  return !!plan?.projected && (plan.status === 'ready' || (plan.status === 'unreachable' && Boolean(plan.route)));
}

function orbitSummary(orbit) {
  if (!orbit?.mode) return '';
  const label = orbitChoices.find(choice => choice.id === orbit.mode)?.label;
  if (!label) return '';
  const distance = Number.isFinite(orbit.distanceAu) ? amount(orbit.distanceAu, ' AU') : '';
  const fraction = orbit.mode === 'best-habitability' && Number.isFinite(orbit.fractionFromPeriapsis) ?
    amount(100 * orbit.fractionFromPeriapsis, '% of the distance range from periapsis') : '';
  const info = [orbit.selectedPosition, distance, fraction].filter(item => item && item !== label).join(' · ');
  const basis = orbit.available === false && orbit.mode !== 'whole-orbit' ? 'Requested orbital basis' : 'Orbital basis';
  return `<p class="terraform-plan-detail">${basis} <strong>${escape(label)}</strong>${info ? ` · ${escape(info)}` : ''}</p>`;
}

function targetOutcome(plan) {
  const { temperature, blockingReasons, zeroColonyCost } = plan.targetAssessment ?? {};
  const temperatureTarget = temperature?.target ?? plan.target?.temperatureC;
  const temperatureOutcome = hasProjection(plan) && Number.isFinite(temperature?.achieved) ?
    ` · Forecast ${amount(temperature.achieved, ' °C')}${temperature.reached === false ? ' · Target unmet' : ''}` : '';
  const goal = Number.isFinite(temperatureTarget) ? `<p class="terraform-form-note">Ideal final temperature
    <strong>${amount(temperatureTarget, ' °C')}</strong>${temperatureOutcome}</p>` : '';
  const reasons = Array.isArray(blockingReasons) ? blockingReasons.filter(reason => reason && !plan.details?.includes(reason)) : [];
  if (reasons.length) return `${goal}<div class="terraform-target-limits"><h3>What limits the result</h3>
    <ul class="terraform-notes">${reasons.map(reason => `<li>${escape(reason)}</li>`).join('')}</ul></div>`;
  if (blockingReasons?.length) return goal;
  const limitingFactor = zeroColonyCost?.limitingFactor || plan.projected?.limitingFactor;
  if (zeroColonyCost?.reached === false && Number.isFinite(zeroColonyCost.bestModelled) && limitingFactor) {
    return `${goal}<p class="terraform-form-note">Colony cost remains at <strong>${amount(zeroColonyCost.bestModelled)}</strong>
      · ${escape(limitingFactor)}</p>`;
  }
  return goal;
}

function gasTable(gases) {
  return Array.isArray(gases) && gases.length ? `<ul class="terraform-gas-list">${gases.map(gas =>
    `<li><span>${escape(gas.name)}${gas.frozenOut ? ' · Frozen' : ''}</span><strong>${atm(gas.partialPressureAtm)}</strong></li>`).join('')}</ul>` :
    '<p>No gas pressures shown.</p>';
}

function waterCheckpoint(step) {
  if (step.waterOrderMode === 'automatic-pressure') {
    const event = step.action === 'remove' ? 'Gas Removed' : 'Terraforming Report';
    const forecast = Number.isFinite(step.switchHydroPercent) ?
      `<small>Estimated water coverage at stop is ${amount(step.switchHydroPercent, '%')}.</small>` : '';
    return `<small>Aurora stops this order at the pressure cutoff and logs the ${event} event.</small>${forecast}`;
  }
  if (!Number.isFinite(step.switchHydroPercent)) {
    return step.stopCondition ? `<small>${escape(step.stopCondition)}</small>` : '';
  }
  const coverage = `<strong>${amount(step.switchHydroPercent, '%')} water coverage</strong>`;
  const action = step.waterOrderMode === 'fleet-message' ?
    `At the fleet message, expect around ${coverage}. Check the result and stop or switch manually.` :
    `Stop or switch manually at ${coverage}.`;
  const vapour = Number.isFinite(step.switchWaterVapourAtm) ?
    `<small>Expect ${atm(step.switchWaterVapourAtm)} of water vapour in the atmosphere at that point.</small>` : '';
  return `<small>${action}</small>${vapour}`;
}

function planTable(steps, date, mode) {
  if (!steps?.length) return '';
  const acrossOrbit = mode === 'whole-orbit' || mode === 'best-habitability';
  const costLabel = acrossOrbit ? 'Highest colony cost across orbit' : mode ? 'Colony cost at planning point' : 'Expected colony cost';
  return `<div class="terraform-table-wrap"><table class="terraform-table terraform-step-table">
    <caption>Orders to enter in Aurora</caption>
    <thead><tr><th scope="col">Step</th><th scope="col">Gas and action</th><th scope="col">Maximum Atm and checkpoints</th>
      <th scope="col">Elapsed</th><th scope="col">${costLabel}</th><th scope="col">Water coverage</th></tr></thead>
    <tbody>${steps.map((step, index) => {
      const action = { add: 'Add', remove: 'Remove', wait: 'Wait' }[step.action] || 'Review';
      const limit = step.action === 'wait' ? '-' : maximumAtm(step.targetAtm);
      const transfer = step.waterTransferAtm > 0 && Number.isFinite(step.waterTransferAtm) ?
        `<small>Estimated water ${step.action === 'remove' ? 'removed' : 'added'} is ${atm(step.waterTransferAtm)} equivalent.</small>` : '';
      const ending = dateLabel(step.finishDate) || dateLabel(date, step.cumulativeYears);
      const cost = acrossOrbit && Object.hasOwn(step.projected ?? {}, 'wholeOrbitColonyCost') ?
        step.projected.wholeOrbitColonyCost : step.projected?.colonyCost;
      return `<tr><th scope="row">${index + 1}</th><td><strong>${action}</strong>${step.gas ? ` <span>${escape(step.gas)}</span>` : ''}</td>
        <td>${limit}${waterCheckpoint(step)}${transfer}</td><td>${amount(step.years, ' years')}${ending ? `<small>${escape(ending)}</small>` : ''}</td>
        <td>${amount(cost)}</td><td>${amount(step.projected?.hydroPercent, '%')}</td></tr>`;
    }).join('')}</tbody></table></div>`;
}

function fleetAlarmField(id, label, copyLabel, value, multiline, disabled) {
  const state = disabled ? 'disabled' : '';
  const field = multiline ? `<textarea id="${id}" rows="3" readonly ${state}>${escape(value)}</textarea>` :
    `<input id="${id}" type="text" value="${escape(value)}" readonly ${state}>`;
  return `<div class="terraform-fleet-alarm-field"><label for="${id}">${label}</label><div>
    ${field}<button type="button" class="button" data-terraform-copy="${id}" ${state}>${copyLabel}</button>
    </div></div>`;
}

function fleetAlarmMarkup(steps, disabled) {
  const alarms = (steps || []).map((step, index) => {
    const alarm = step.fleetMessage;
    if (step.waterOrderMode !== 'fleet-message' || !Number.isSafeInteger(alarm?.delaySeconds) ||
        alarm.delaySeconds <= 0 || !alarm.message) return '';
    const id = `terraform-fleet-alarm-${index + 1}`;
    const eta = dateLabel(alarm.etaDate);
    return `<section class="terraform-fleet-alarm" data-terraform-fleet-alarm aria-labelledby="${id}">
      <h4 id="${id}">Step ${index + 1} · ${step.action === 'remove' ? 'Remove' : 'Add'} ${escape(step.gas)}</h4>
      ${eta ? `<p class="terraform-form-note">Estimated alarm date <strong>${escape(eta)}</strong></p>` : ''}
      ${fleetAlarmField(`${id}-delay`, 'Order Delay (seconds)', 'Copy delay', alarm.delaySeconds, false, disabled)}
      ${fleetAlarmField(`${id}-message`, 'Message Text', 'Copy message', alarm.message, true, disabled)}
      <p class="terraform-form-note" data-terraform-copy-status role="status"></p>
    </section>`;
  }).join('');
  return alarms ? `<section class="terraform-fleet-alarms" aria-labelledby="terraform-fleet-alarms-heading">
    <h3 id="terraform-fleet-alarms-heading">Fleet message alarms</h3>
    <p class="terraform-form-note">Start a one-off <strong>Send Message</strong> order at the fleet’s current location when you start each listed water step. Leave <strong>Cycle Moves</strong> off. Check the result when the message arrives.</p>
    ${alarms}</section>` : '';
}

function planMarkup(result, changed, busy) {
  if (!result?.plan) return '';
  const { plan, gameDate, bodyName } = result;
  const ready = plan.status === 'ready' && plan.reached !== false;
  const unavailable = plan.status === 'unavailable';
  const projected = hasProjection(plan) ? plan.projected : null;
  const atPoint = projected && plan.orbit?.available === true && Number.isFinite(projected.pointTemperatureC);
  const headline = unavailable ? 'Forecast unavailable' : ready ? 'Recommended plan' :
    projected ? 'Closest modelled plan' : 'No viable terraforming plan';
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
    ${orbitSummary(plan.orbit)}
    ${plan.details ? `<p class="terraform-plan-detail">${escape(plan.details)}</p>` : ''}
    ${targetOutcome(plan)}
    ${plan.current || projected ? `<div class="terraform-table-wrap"><table class="terraform-table ${atPoint ? 'terraform-orbit-table' : ''}">
      <caption>Environmental and population forecast</caption>
      <thead><tr><th scope="col">Measure</th><th scope="col">Current estimate</th>
        ${atPoint ? '<th scope="col">Before work at planning point</th>' : ''}
        ${projected ? `<th scope="col">${atPoint ? 'Projected at planning point' : 'Projected'}</th>` : ''}</tr></thead>
      <tbody>${forecastRows(plan.current, projected, atPoint, plan.orbit?.mode)}</tbody></table></div>` : ''}
    ${plan.target?.hydroAutomatic && Number.isFinite(plan.target?.hydroPercent) ?
      `<p>Automatic water target <strong>${amount(plan.target.hydroPercent, '%')}</strong></p>` : ''}
    ${Number.isFinite(plan.effectiveRateAtmPerYear) ? `<p>Modelled terraforming output <strong>${atm(plan.effectiveRateAtmPerYear)} per year</strong></p>` : ''}
    ${planTable(plan.steps, gameDate, plan.orbit?.mode)}
    ${fleetAlarmMarkup(plan.steps, changed || busy)}
    ${plan.current?.gases?.length || projected?.gases?.length ? `<details>
      <summary>Atmospheric gas breakdown</summary><div class="terraform-grid-two"><div><h3>Current gases</h3>${gasTable(plan.current?.gases)}</div>
      ${projected ? `<div><h3>${atPoint ? 'Projected gases at planning point' : 'Projected gases'}</h3>${gasTable(projected.gases)}</div>` : ''}
      </div></details>` : ''}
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
      ...(fields.targetTemperatureC === '' ? {} : { targetTemperatureC: Number(fields.targetTemperatureC) }),
      orbitMode: fields.orbitMode,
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
    root.querySelector('[data-terraform-results]').innerHTML = planMarkup(result, !currentResult(), busy) + artisticPanel();
  }

  function draw() {
    if (!root) return;
    const body = data?.body;
    const currentOrder = body?.activeOrder;
    const order = currentOrder?.gas ? `<p class="terraform-form-note">Current order <strong>${escape([
      ({ remove: 'Remove', add: 'Add' })[currentOrder.action], currentOrder.gas,
      currentOrder.targetAtm === 0 ? '· Maximum Atm ' + maximumAtm(currentOrder.targetAtm) :
        Number.isFinite(currentOrder.targetAtm) && currentOrder.targetAtm > 0 ? 'to ' + atm(currentOrder.targetAtm) : '',
    ].filter(Boolean).join(' '))}</strong></p>` : '';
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
          <span>${escape([body.speciesName || data.speciesName, synced].filter(Boolean).join(' · '))}</span></div>${selectedBodyCost(body)}${order}` : ''}
        ${busy === 'loading' ? '<p role="status" class="terraform-form-note">Reading the synced world data.</p>' : ''}
        <form data-terraform-form>
          <fieldset ${busy || !body || data.syncRequired ? 'disabled' : ''}><div class="terraform-grid-two">
            ${numericField('targetCost', 'Maximum colony cost', fields.targetCost, 0, 100, { required: true })}
            ${numericField('targetHydro', 'Target water coverage (%)', fields.targetHydro, 0, 100, { placeholder: 'Automatic' })}
            ${numericField('targetTemperatureC', 'Ideal final temperature (°C)', fields.targetTemperatureC, -273.15, 2000,
              { placeholder: 'Optional' })}
            <label class="form-field"><span>Orbital planning basis</span>
              <select name="orbitMode" data-terraform-field="orbitMode">${optionsMarkup(orbitChoices, fields.orbitMode)}</select></label>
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
    if (control.matches('select[data-terraform-field]')) {
      edit(event);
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
    if (control.matches('[data-terraform-field]') && fields[control.name] !== control.value) {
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
    const copy = event.target.closest('[data-terraform-copy]');
    if (copy && !busy && currentResult()) {
      void copyFleetAlarm(copy);
      return;
    }
    if (!lore || busy) return;
    if (event.target.closest('[data-terraform-artwork]') && canPublish()) {
      onOpenArtwork?.('terraforming', data.body.bodyId, { scenario: result.scenario || input() });
    }
    if (event.target.closest('[data-terraform-open-report]') && savedReport?.savedReportId) {
      onOpenReport?.(savedReport.systemId, savedReport.bodyId, savedReport.savedReportId);
    }
  }

  async function copyFleetAlarm(control) {
    const alarm = control.closest('[data-terraform-fleet-alarm]');
    const field = alarm.querySelector(`#${control.dataset.terraformCopy}`);
    const status = alarm.querySelector('[data-terraform-copy-status]');
    status.textContent = '';
    try {
      await navigator.clipboard.writeText(field.value);
      status.textContent = 'Copied to clipboard.';
    } catch {
      if (!field.isConnected) return;
      field.focus();
      field.select();
      status.textContent = 'Press Ctrl+C to copy the selected field.';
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
