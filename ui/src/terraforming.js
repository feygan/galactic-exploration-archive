import { escapeText as escape, icon } from './views.js';
import { nextSort, sortHeader, sortRows } from './table-sort.js';

const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 3 });
const headcount = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 });
const colonyCostFormat = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 4 });
const pressure = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 10, useGrouping: false });
const detailNumber = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 10 });
const proportion = new Intl.NumberFormat('en-GB', { style: 'percent', maximumFractionDigits: 6 });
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
  constructionTurnDays: '', operatingColonyId: '', plannedGroundFacilities: '', atmospherePreference: 'fastest',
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
  return `<label class="form-field"><span id="terraform-scope-${name}">${label}</span>
    <select aria-labelledby="terraform-scope-${name}" data-terraform-scope="${name}" ${disabled ? 'disabled' : ''}>
    ${optionsMarkup(options, current, placeholder)}</select></label>`;
}

function bodyColonyCost(body) {
  if (['not-colonisable', 'not-terraformable'].includes(body.colonyCostStatus)) return 'N/A';
  if (!Number.isFinite(body.colonyCost) || body.colonyCost < 0) return 'unknown';
  const prefix = body.colonyCostStatus === 'estimated' ? '≈' : '';
  const suffix = body.colonyCostSuffix ? ` ${body.colonyCostSuffix}` : '';
  return prefix + colonyCostFormat.format(body.colonyCost) + suffix;
}

function selectedBodyCost(body) {
  if (!body) return '';
  const label = body.colonyCostStatus === 'estimated' ? 'Estimated current colony cost' :
    body.colonyCostStatus === 'known' ? 'Colony cost in save' : 'Colony cost';
  const saved = body.colonyCostStatus === 'estimated' && Number.isFinite(body.recordedColonyCost) ?
    ` · Saved colony value ${escape(colonyCostFormat.format(body.recordedColonyCost))}` : '';
  return `<p class="terraform-form-note">${label} <strong>${escape(bodyColonyCost(body))}</strong>${
    body.colonyCostReason ? ` · ${escape(body.colonyCostReason)}` : ''}${saved}</p>`;
}

function precise(value, unit = '') {
  if (!Number.isFinite(value)) return 'Unavailable';
  return (value !== 0 && Math.abs(value) < 1e-10 ? value.toExponential(7) : detailNumber.format(value)) + unit;
}

function factor(value) {
  return Number.isFinite(value) ? '×' + precise(value) : 'Unavailable';
}

function percent(value) {
  return Number.isFinite(value) ? proportion.format(value) : 'Unavailable';
}

function leader(value, raw, applied = raw) {
  const name = value?.name || (value?.commanderId ? 'Commander #' + value.commanderId : Number.isFinite(raw) ? 'Unassigned' : '');
  const details = [name, factor(applied)];
  if (Number.isFinite(raw) && raw !== applied) details.push(percent(raw - 1) + ' personal bonus');
  return details.filter(Boolean).join(' · ');
}

function valuesMarkup(rows, className = '') {
  return `<dl class="terraform-factor-list ${className}">${rows.map(([label, value]) =>
    `<div><dt>${escape(label)}</dt><dd>${escape(value)}</dd></div>`).join('')}</dl>`;
}

function facilityContents(items, scope, sort) {
  const rows = sortRows(items, sort, {
    name: item => item.name, count: item => item.count, unitWeight: item => item.unitWeight,
    workersMillionsPerUnit: item => item.workersMillionsPerUnit, workersDemandMillions: item => item.workersDemandMillions,
    staffedWorkersMillions: item => item.staffedWorkersMillions,
  });
  return `<caption>Ground installations</caption><thead><tr>
      ${sortHeader('Installation', 'name', sort, { scope })}${sortHeader('Count', 'count', sort, { scope })}
      ${sortHeader('Terraforming value per unit', 'unitWeight', sort, { scope })}
      ${sortHeader('Workforce per unit', 'workersMillionsPerUnit', sort, { scope })}
      ${sortHeader('Workforce required', 'workersDemandMillions', sort, { scope })}
      ${sortHeader('Workforce supported', 'staffedWorkersMillions', sort, { scope })}
    </tr></thead><tbody>${rows.map(item => `<tr><th scope="row">${escape(item.name)}</th><td>${precise(item.count)}</td>
      <td>${precise(item.unitWeight)}</td><td>${precise(item.workersMillionsPerUnit, ' million')}</td>
      <td>${precise(item.workersDemandMillions, ' million')}</td>
      <td>${precise(item.staffedWorkersMillions, ' million')}</td></tr>`).join('')}</tbody>`;
}

function facilityMarkup(items, scope, sort) {
  if (!Array.isArray(items)) return '<p class="terraform-form-note">Installation data unavailable in this sync.</p>';
  if (!items.length) return '<p class="terraform-form-note">Terraforming installation list is empty.</p>';
  return `<div class="terraform-table-wrap"><table class="terraform-table terraform-facility-table">
    ${facilityContents(items, scope, sort)}</table></div>`;
}

function assignmentMarkup(assignment) {
  const status = {
    assigned: 'Assigned to this colony',
    eligible: 'Eligible to join on the next update',
    unconfirmed: 'Colony assignment is unconfirmed',
  }[assignment];
  return status ? `<p class="terraform-form-note">${status}</p>` : '';
}

function commandMarkup(command) {
  const status = ({
    'out-of-range': 'Outside command range',
    vacant: 'Vacant',
    ineffective: 'Commander not effective',
    unknown: 'Effectiveness unavailable',
  })[command.status];
  const scope = Number.isFinite(command.jumpDistance) && Number.isFinite(command.jumpRange) ?
    `${precise(command.jumpDistance)} of ${precise(command.jumpRange)} jumps` : '';
  return [
    command.commander?.name, factor(command.modifier),
    Number.isFinite(command.weight) ? `${percent(command.weight)} of personal bonus` : '',
    scope, status,
  ].filter(Boolean).join(' · ');
}

function shipCapacityMarkup(ship, expanded) {
  const id = 'ship-' + ship.shipId;
  const title = ship.name || ('Ship #' + ship.shipId);
  const modules = Number.isFinite(ship.workingModules) && Number.isFinite(ship.modules) ?
    `${precise(ship.workingModules)} of ${precise(ship.modules)}` : precise(ship.modules);
  const crew = Number.isFinite(ship.crew) && Number.isFinite(ship.requiredCrew) ?
    `${precise(ship.crew)} of ${precise(ship.requiredCrew)}` : precise(ship.crew);
  const commands = ship.navalAdminCommands || [];
  const administration = Number.isFinite(ship.navalAdminModifier) ? factor(ship.navalAdminModifier) :
    Number.isFinite(ship.navalAdminEstimatedModifier) ? factor(ship.navalAdminEstimatedModifier) + ' estimate' : 'Unavailable';
  const effective = Number.isFinite(ship.effectiveModules) ? precise(ship.effectiveModules, ' module equivalents') :
    Number.isFinite(ship.estimatedModules) ? precise(ship.estimatedModules, ' module equivalents (estimate)') : 'Unavailable';
  return `<details class="terraform-ship-capacity" data-terraform-open="${escape(id)}" ${expanded.get(id) ? 'open' : ''}>
    <summary><strong>${escape(title)}</strong>${ship.fleetName ? `<span>${escape(ship.fleetName)}</span>` : ''}
      <span>${escape(modules)} modules</span></summary>
    ${valuesMarkup([
      ['Working modules', modules], ['Damaged modules', precise(ship.damagedModules)],
      ['Staffed crew', crew], ['Crew modifier', factor(ship.crewModifier)],
      ['Ship commander', leader(ship.commander, ship.commanderModifier ?? ship.commander?.bonus)],
      ['Naval administration', administration], ['Effective orbital capacity', effective],
    ])}
    ${assignmentMarkup(ship.assignment)}
    ${commands.length ? `<h3>Naval command bonuses</h3>${valuesMarkup(commands.map(command => [
      command.name || ('Naval command #' + command.commandId), commandMarkup(command),
    ]))}` : ''}</details>`;
}

function people(millions) {
  return Number.isFinite(millions) ? headcount.format(millions * 1e6) : 'Unavailable';
}

function workforceMarkup(colony, id) {
  const workforce = colony.workforce || {};
  const staffing = workforce.orbitalStaffing;
  const headingId = 'terraform-workforce-' + id;
  let estimate = 'Unavailable';
  if (staffing?.status === 'no-terraformers') estimate = 'No ground terraforming facilities';
  else if (staffing?.status === 'full') estimate = '0 additional people needed';
  else if (staffing?.status === 'ready' && Number.isFinite(staffing.additionalOrbitalPopulationMillions)) {
    const count = Math.round(staffing.additionalOrbitalPopulationMillions * 1e6);
    estimate = headcount.format(count) + (count === 1 ? ' person' : ' people');
  }
  const reason = staffing ? staffing.reason : 'Select Sync to read orbital population and workforce allocation from your Aurora save.';
  return `<section class="terraform-workforce" aria-labelledby="${escape(headingId)}">
    <h4 id="${escape(headingId)}">Colony workforce</h4>
    <div class="terraform-staffing-estimate">
      <p>Additional orbital population for full ground terraformer staffing</p>
      <strong>${escape(estimate)}</strong>
      ${reason ? `<p class="terraform-form-note">${escape(reason)}</p>` : ''}
    </div>
    ${staffing ? valuesMarkup([
      ['Surface population', people(staffing.surfacePopulationMillions)],
      ['Orbital population in arks', people(staffing.orbitalPopulationMillions)],
      ['Agriculture and environment', people(staffing.agricultureMillions)],
      ['Service industries', people(staffing.servicesMillions)],
      ['Workers available to industry', people(staffing.industryAvailableMillions)],
      ['Workers needed by industry', people(staffing.industryDemandMillions)],
      ['Industrial worker shortfall', people(staffing.industryShortfallMillions)],
      ...(staffing.industrySpareMillions > 0 ? [['Workers available for new industry', people(staffing.industrySpareMillions)]] : []),
    ]) : ''}
    ${valuesMarkup([
      ...(!Number.isFinite(staffing?.industryAvailableMillions) && Number.isFinite(workforce.availableMillions)
        ? [['Industrial workers at saved efficiency', people(workforce.availableMillions)]] : []),
      ...(!staffing ? [['Workforce required across colony', people(workforce.demandMillions)]] : []),
      ['Installation workforce required', people(workforce.installationDemandMillions)],
      ['Shipyard workforce required', people(workforce.shipyardDemandMillions)],
      ['Terraforming workforce required', people(workforce.terraformingDemandMillions)],
      ['Terraformer staffing at saved efficiency', people(workforce.terraformingStaffedMillions)],
      ['Saved workforce efficiency', percent(colony.efficiency)],
    ])}
  </section>`;
}

function colonyCapacityMarkup(colony, expanded, operatingId, multiple, sorts) {
  const id = 'colony-' + colony.colonyId;
  const title = colony.name || ('Colony #' + colony.colonyId);
  const sectorBonus = colony.sectorGovernor?.bonus ?? colony.sectorGovernorBonus;
  const sectorFactor = colony.sectorGovernorModifier ?? (Number.isFinite(sectorBonus) ? 1 + (sectorBonus - 1) / 4 : null);
  const open = expanded.get(id) ?? (!multiple || colony.colonyId === operatingId);
  const estimated = colony.groundEffectiveUnits == null && colony.groundEstimatedUnits != null ||
    colony.orbitalEffectiveUnits == null && colony.orbitalEstimatedUnits != null;
  return `<details class="terraform-colony-capacity" data-terraform-open="${escape(id)}" ${open ? 'open' : ''}>
    <summary><strong>${escape(title)}</strong><span>${precise(colony.effectiveRateAtmPerYear, ' atm/year')}${estimated ? ' estimate' : ''}</span></summary>
    ${workforceMarkup(colony, id)}
    ${facilityMarkup(colony.groundInstallations, id, sorts.get(id))}
    ${valuesMarkup([
      ['Planetary governor', leader(colony.governor, colony.governor?.bonus ?? colony.governorBonus)],
      ['Sector governor', leader(colony.sectorGovernor, sectorBonus, sectorFactor)],
      ['Radiation', Number.isFinite(colony.radiationLevel) ?
        `${precise(colony.radiationLevel)} · ${factor(colony.radiationModifier)}` : factor(colony.radiationModifier)],
      ['Unrest and stability', Number.isFinite(colony.unrest) ?
        `${precise(colony.unrest)} unrest · ${factor(colony.stability)}` : factor(colony.stability)],
      ['Political status', colony.politicalStatus == null ? factor(colony.politicalProductionModifier) :
        `${colony.politicalStatus} · ${factor(colony.politicalProductionModifier)}`],
      ['Effective ground capacity', precise(colony.groundEffectiveUnits ?? colony.groundEstimatedUnits, ' installation equivalents')],
      ['Ground output', precise(colony.groundRateAtmPerYear, ' atm/year')],
      ['Effective orbital capacity', precise(colony.orbitalEffectiveUnits ?? colony.orbitalEstimatedUnits, ' module equivalents')],
      ['Orbital output', precise(colony.orbitalRateAtmPerYear, ' atm/year')],
    ])}
    ${colony.orbitalShips?.length ? `<section class="terraform-orbital-ships"><h3>Orbital terraformers</h3>
      ${colony.orbitalShips.map(ship => shipCapacityMarkup(ship, expanded)).join('')}</section>` : ''}
  </details>`;
}

function capacityMarkup(body, capacity, operating, expanded, sorts) {
  if (!body || !capacity) return '';
  const colonies = capacity.colonies || [];
  const gross = operating?.effectiveRateAtmPerYear ?? capacity.rate;
  const noModifiers = capacity.groundEstimate || capacity.orbitalEstimate;
  const installations = colonies.length && colonies.every(colony => Number.isFinite(colony.groundFacilityCount)) ?
    colonies.reduce((count, colony) => count + colony.groundFacilityCount, 0) : body.installations ?? capacity.installations;
  return `<section class="terraform-capacity" aria-labelledby="terraform-capacity-heading">
    <div class="terraform-capacity-title">
      <h3 id="terraform-capacity-heading">Synced terraforming capacity</h3>
      <p>${operating?.name ? escape(operating.name) + ' · ' : ''}<strong>${precise(gross, ' atm/year')}</strong>${noModifiers ? ' estimate' : ''}</p>
    </div>
    ${valuesMarkup([
      ['Civilisation tech per unit', precise(capacity.rateAtmPerUnitYear, ' atm/year')],
      ['Campaign terraforming speed', percent(capacity.gameSpeed)],
      ['Body size vs Earth', factor(capacity.surfaceMultiplier)],
      ['Ground installations on body', precise(installations)],
      ['Orbital modules on body', precise(body.orbitalModules ?? capacity.orbitalModules)],
    ], 'terraform-rate-factors')}
    ${noModifiers ? '<p class="terraform-form-note">Some rate modifiers are unavailable in this sync. Missing values are marked below.</p>' : ''}
    ${colonies.length ? `<div class="terraform-capacity-colonies">
      ${colonies.map(colony => colonyCapacityMarkup(colony, expanded, operating?.colonyId ?? capacity.operatingColonyId,
        colonies.length > 1, sorts)).join('')}
    </div>` : '<p class="terraform-form-note">Synced colony list is empty.</p>'}
  </section>`;
}

function cycleNote(capacity) {
  if (!capacity) return '';
  const actual = capacity.actualConstructionTurnSeconds ?? capacity.recentConstructionSeconds;
  const cadence = [
    Number.isFinite(actual) ? `Recent update ${precise(actual / 86400, ' days')}` : '',
    Number.isFinite(capacity.minimumConstructionSeconds) ? `Game minimum ${precise(capacity.minimumConstructionSeconds / 86400, ' days')}` : '',
    Number.isFinite(capacity.constructionElapsedSeconds) && capacity.constructionElapsedSeconds > 0 ?
      `Already elapsed ${precise(capacity.constructionElapsedSeconds / 86400, ' days')}` : '',
  ].filter(Boolean);
  return cadence.length ? `<p class="terraform-form-note">${escape(cadence.join(' · '))}</p>` : '';
}

function activeOrdersMarkup(orders) {
  return orders.filter(order => order?.gas || order?.gasName).map(order => {
    const action = ({ remove: 'Remove', add: 'Add' })[order.action];
    const limit = order.targetAtm === 0 ? '· Maximum Atm ' + maximumAtm(order.targetAtm) :
      Number.isFinite(order.targetAtm) && order.targetAtm > 0 ? 'to ' + atm(order.targetAtm) : '';
    const text = [action, order.gas || order.gasName, limit].filter(Boolean).join(' ');
    return `<p class="terraform-form-note">Current order${order.colonyName ? ' · ' + escape(order.colonyName) : ''} <strong>${escape(text)}</strong></p>`;
  }).join('');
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

function forecastRows(current, projected, atPoint, mode, sort) {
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
  return sortRows(rows, sort, { measure: row => row[0] }).map(([label, key, unit, pointKey]) => {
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

function forecastAtPoint(plan, projected) {
  return projected && plan.orbit?.available === true && Number.isFinite(projected.pointTemperatureC);
}

function forecastContents(plan, projected, atPoint, sort) {
  return `<caption>Environmental and population forecast</caption>
    <thead><tr>${sortHeader('Measure', 'measure', sort, { scope: 'forecast' })}<th scope="col">Current estimate</th>
      ${atPoint ? '<th scope="col">Before work at planning point</th>' : ''}
      ${projected ? `<th scope="col">${atPoint ? 'Projected at planning point' : 'Projected'}</th>` : ''}</tr></thead>
    <tbody>${forecastRows(plan.current, projected, atPoint, plan.orbit?.mode, sort)}</tbody>`;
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

function gasContents(gases, scope, sort) {
  const rows = sortRows(gases, sort, { name: gas => gas.name, pressure: gas => gas.partialPressureAtm });
  return `<thead><tr>${sortHeader('Gas', 'name', sort, { scope })}
    ${sortHeader('Partial pressure', 'pressure', sort, { scope })}</tr></thead><tbody>${rows.map(gas =>
    `<tr><th scope="row">${escape(gas.name)}${gas.frozenOut ? ' · Frozen' : ''}</th>
      <td>${atm(gas.partialPressureAtm)}</td></tr>`).join('')}</tbody>`;
}

function gasTable(gases, title, scope, sort) {
  return `<div><h3 id="terraform-${scope}">${title}</h3>${Array.isArray(gases) && gases.length ?
    `<div class="terraform-table-wrap"><table class="terraform-table" aria-labelledby="terraform-${scope}">
      ${gasContents(gases, scope, sort)}</table></div>` : '<p>No gas pressures shown.</p>'}</div>`;
}

function waterCheckpoint(step) {
  if (step.waterOrderMode === 'pressure-unavailable') {
    const reason = step.waterOrderReason || 'The model could not identify a working automatic cutoff.';
    return `<small>${escape(reason)}</small><small>Enable lore to use a fleet alarm for this step.</small>`;
  }
  if (step.waterOrderMode === 'automatic-pressure') {
    const event = step.action === 'remove' ? 'Gas Removed' : 'Terraforming Report';
    const readings = [
      Number.isFinite(step.switchHydroPercent) ? `${precise(step.switchHydroPercent, '%')} water coverage` : '',
      Number.isFinite(step.switchWaterVapourAtm) ? `${atm(step.switchWaterVapourAtm)} of vapour` : '',
    ].filter(Boolean);
    const forecast = readings.length ? `<small>Forecast at stop ${escape(readings.join(' · '))}</small>` : '';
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

function terrainOrdersMarkup(steps, gasIds) {
  const orders = [];
  const directGases = new Set();
  let otherGases = false;
  for (const [index, step] of (steps || []).entries()) {
    if (step.action !== 'add' && step.action !== 'remove') continue;
    if (gasIds?.includes(step.gasId)) directGases.add(step.gas);
    else otherGases = true;
    const limit = step.waterOrderMode === 'pressure-unavailable' ? 'No usable pressure cutoff' :
      Number.isFinite(step.targetAtm) ? 'Maximum Atm ' + maximumAtm(step.targetAtm) : 'See the stopping condition for this order.';
    const alarm = step.fleetMessage;
    const timer = step.waterOrderMode === 'fleet-message' && Number.isSafeInteger(alarm?.delaySeconds) ?
      `<small>Set the fleet’s <strong>Order Delay (seconds)</strong> to ${alarm.delaySeconds} when starting this water order.</small>` : '';
    orders.push(`<li><a href="#terraform-order-${index + 1}">Step ${index + 1}</a>
      <strong>${step.action === 'add' ? 'Add' : 'Remove'} ${escape(step.gas)}</strong> · ${escape(limit)}${timer}${waterCheckpoint(step)}</li>`);
  }
  const direct = otherGases && directGases.size ?
    `<p>The listed terrain conditions involve <strong>${escape([...directGases].join(', '))}</strong>. Enter every order below in sequence to reproduce the forecast.</p>` : '';
  return `<div class="terraform-terrain-orders"><h4>Gas orders in Aurora</h4>${orders.length ?
    `<p>In <strong>Economics → Environment</strong>, select the gas. Tick <strong>Add Gas to Atmosphere</strong> to add it or clear the box to remove it. <strong>Maximum Atm</strong> is the cutoff for that gas.</p>
      ${direct}<ol>${orders.join('')}</ol><a href="#terraform-orders">See the complete order sequence and timing</a>` :
    '<p>This calculated plan calls for no gas orders.</p>'}</div>`;
}

function terrainGuidanceMarkup(option, steps) {
  if (!option) return '';
  const guide = option.guidance;
  const heading = `<h3 id="terraform-terrain-guidance-heading">Environmental settings for ${escape(option.label)}</h3>`;
  if (!guide) return heading + '<p>Sync and select Calculate plan to refresh the terrain guidance.</p>';
  const settings = guide.settings.map(item => `<div><dt>${escape(item.label)}</dt><dd><strong>${escape(item.value)}</strong>
    ${item.detail ? `<span>${escape(item.detail)}</span>` : ''}</dd></div>`).join('');
  const checks = guide.checks.map(item => `<tr><th scope="row">${escape(item.label)}</th>
    <td>${escape(item.required)}</td><td>${escape(item.forecast)}</td></tr>`).join('');
  return `${heading}
    <dl class="terraform-terrain-settings">${settings}</dl>
    <p class="terraform-form-note">To try another target, edit the <a href="#terraform-targets">planning fields</a> and select <strong>Calculate plan</strong> to update the orders.</p>
    <table class="terraform-table terraform-terrain-checks"><caption>Conditions to check in Aurora</caption>
      <thead><tr><th scope="col">Condition</th><th scope="col">Required</th><th scope="col">Forecast</th></tr></thead><tbody>${checks}</tbody></table>
    ${guide.orbit ? `<p class="terraform-form-note">${escape(guide.orbit)}</p>` : ''}
    ${terrainOrdersMarkup(steps, guide.gasIds)}
    <div class="terraform-terrain-trigger"><h4>When the terrain can change</h4><p>${escape(guide.trigger)}</p>
      <p>After a terraforming update in Aurora, check <strong>Economics → Environment → Dominant Terrain</strong>.</p></div>`;
}

function planTable(steps, date, mode) {
  if (!steps?.length) return '';
  const acrossOrbit = mode === 'whole-orbit' || mode === 'best-habitability';
  const costLabel = acrossOrbit ? 'Highest colony cost across orbit' : mode ? 'Colony cost at planning point' : 'Expected colony cost';
  return `<div class="terraform-table-wrap"><table class="terraform-table terraform-step-table">
    <caption id="terraform-orders" tabindex="-1">Orders to enter in Aurora</caption>
    <thead><tr><th scope="col">Step</th><th scope="col">Gas and action</th><th scope="col">Maximum Atm and checkpoints</th>
      <th scope="col">Elapsed</th><th scope="col">${costLabel}</th><th scope="col">Water coverage</th></tr></thead>
    <tbody>${steps.map((step, index) => {
      const action = { add: 'Add', remove: 'Remove', wait: 'Wait' }[step.action] || 'Review';
      const limit = step.waterOrderMode === 'pressure-unavailable' ? 'No usable cutoff' :
        step.action === 'wait' ? '—' : maximumAtm(step.targetAtm);
      const transfer = step.waterTransferAtm > 0 && Number.isFinite(step.waterTransferAtm) ?
        `<small>Estimated water ${step.action === 'remove' ? 'removed' : 'added'} is ${atm(step.waterTransferAtm)} equivalent.</small>` : '';
      const ending = dateLabel(step.finishDate) || dateLabel(date, step.cumulativeYears);
      const cost = acrossOrbit && Object.hasOwn(step.projected ?? {}, 'wholeOrbitColonyCost') ?
        step.projected.wholeOrbitColonyCost : step.projected?.colonyCost;
      return `<tr id="terraform-order-${index + 1}" tabindex="-1"><th scope="row">${index + 1}</th><td><strong>${action}</strong>${step.gas ? ` <span>${escape(step.gas)}</span>` : ''}</td>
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

function planMarkup(result, changed, busy, sorts) {
  if (!result?.plan) return '';
  const { plan, gameDate, bodyName } = result;
  const ready = plan.status === 'ready' && plan.reached !== false;
  const unavailable = plan.status === 'unavailable';
  const projected = hasProjection(plan) ? plan.projected : null;
  const atPoint = forecastAtPoint(plan, projected);
  const headline = unavailable ? 'Forecast unavailable' : ready ? 'Recommended plan' :
    projected ? 'Closest modelled plan' : 'No viable terraforming plan';
  const ending = dateLabel(plan.finishDate) || dateLabel(gameDate, plan.years);
  const notes = [...(Array.isArray(plan.assumptions) ? plan.assumptions : []), ...(Array.isArray(plan.warnings) ? plan.warnings : [])];
  const cadence = plan.capacity ?? {};
  const plannedCount = cadence.plannedGroundFacilities;
  const override = Number.isInteger(plannedCount);
  const basis = [
    cadence.operatingColonyName,
    Number.isFinite(cadence.constructionTurnDays) ? `${precise(cadence.constructionTurnDays)}-day planned turns` : '',
    Number.isFinite(cadence.effectiveConstructionDays) && cadence.effectiveConstructionDays !== cadence.constructionTurnDays ?
      `Effective update every ${precise(cadence.effectiveConstructionDays, ' days')}` : '',
    Number.isFinite(cadence.firstConstructionDays) ? `First update in ${precise(cadence.firstConstructionDays, ' days')}` : '',
    Number.isFinite(cadence.firstConstructionOutputDays) && cadence.firstConstructionOutputDays !== cadence.firstConstructionDays ?
      `${precise(cadence.firstConstructionOutputDays, ' days')} of output in the first update` : '',
  ].filter(Boolean).join(' · ');
  const alternatives = Array.isArray(plan.alternatives) ? plan.alternatives : [];
  const alternativeRows = alternatives.map(item => `<li><span>${escape(item.route)}</span>
    <strong>${amount(item.years, ' years')}${item.reached === false ? ' · Targets unmet' : ''}</strong></li>`).join('');
  return `<section class="widget terraform-plan" aria-labelledby="terraform-plan-heading">
    <div class="terraform-plan-title"><div><h2 id="terraform-plan-heading" tabindex="-1">${headline}</h2>
    <p>${escape([bodyName, plan.route].filter(Boolean).join(' · '))}</p></div>
    ${Number.isFinite(plan.years) ? `<div class="terraform-duration"><strong>${amount(plan.years, ' years')}</strong>
      ${ending ? `<span>Estimated finish ${escape(ending)}</span>` : ''}</div>` : ''}</div>
    ${changed ? '<p class="terraform-feedback" role="status">Inputs changed. Calculate again to update this plan.</p>' : ''}
    ${override ? `<section class="terraform-planned-output" aria-label="Forecast capacity">
      <h3>Forecast with ${precise(plannedCount)} fully staffed ground ${plannedCount === 1 ? 'facility' : 'facilities'}</h3>
      ${valuesMarkup([
        ['Rate from saved setup', precise(cadence.syncedRateAtmPerYear, ' atm/year')],
        ['Planned ground output', precise(cadence.groundRateAtmPerYear, ' atm/year')],
        ['Orbital output', precise(cadence.orbitalRateAtmPerYear, ' atm/year')],
        ['Planned total output', precise(cadence.rate, ' atm/year')],
      ])}
      ${cadence.groundEstimate || cadence.orbitalEstimate ? '<p class="terraform-form-note">The planned rate includes estimated modifiers. See Forecast assumptions and limits for details.</p>' : ''}
    </section>` : ''}
    ${orbitSummary(plan.orbit)}
    ${plan.details ? `<p class="terraform-plan-detail">${escape(plan.details)}</p>` : ''}
    ${basis ? `<p class="terraform-plan-detail">${escape(basis)}</p>` : ''}
    ${targetOutcome(plan)}
    ${plan.current || projected ? `<div class="terraform-table-wrap"><table class="terraform-table ${atPoint ? 'terraform-orbit-table' : ''}">
      ${forecastContents(plan, projected, atPoint, sorts.get('forecast'))}</table></div>` : ''}
    ${plan.target?.hydroAutomatic && Number.isFinite(plan.target?.hydroPercent) ?
      `<p>Automatic water target <strong>${amount(plan.target.hydroPercent, '%')}</strong></p>` : ''}
    ${!override && Number.isFinite(plan.effectiveRateAtmPerYear) ? `<p>Modelled terraforming output <strong>${atm(plan.effectiveRateAtmPerYear)} per year</strong></p>` : ''}
    ${planTable(plan.steps, gameDate, plan.orbit?.mode)}
    ${fleetAlarmMarkup(plan.steps, changed || busy)}
    ${plan.current?.gases?.length || projected?.gases?.length ? `<details>
      <summary>Atmospheric gas breakdown</summary><div class="terraform-grid-two">
      ${gasTable(plan.current?.gases, 'Current gases', 'current-gases', sorts.get('current-gases'))}
      ${projected ? gasTable(projected.gases, atPoint ? 'Projected gases at planning point' : 'Projected gases',
        'projected-gases', sorts.get('projected-gases')) : ''}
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
  let calculationError = '';
  let sequence = 0;
  const openCapacityDetails = new Map();
  const sorts = new Map();

  function input() {
    return {
      bodyId: data?.body?.bodyId, targetCost: Number(fields.targetCost),
      ...(fields.targetHydro === '' ? {} : { targetHydro: Number(fields.targetHydro) }),
      ...(fields.targetTemperatureC === '' ? {} : { targetTemperatureC: Number(fields.targetTemperatureC) }),
      orbitMode: fields.orbitMode,
      atmospherePreference: lore ? fields.atmospherePreference : 'fastest',
      loreEnabled: lore,
      ...(fields.plannedGroundFacilities === '' ? {} : { plannedGroundFacilities: Number(fields.plannedGroundFacilities) }),
      ...(fields.constructionTurnDays === '' ? {} : { constructionTurnDays: Number(fields.constructionTurnDays) }),
      ...(fields.operatingColonyId === '' ? {} : { operatingColonyId: Number(fields.operatingColonyId) }),
    };
  }

  function currentResult() {
    return !!result && signature === JSON.stringify(input()) && !root?.querySelector('[data-terraform-field]:invalid');
  }

  function canPublish() {
    return currentResult() && result.plan?.status !== 'unavailable';
  }

  function terrainUnavailable(terrain, invalid) {
    if (busy === 'loading') return { reason: 'GEA is reading the selected world.', action: 'Wait for its synced data to load.' };
    if (busy === 'plan') return { reason: 'GEA is calculating the final environment.', action: 'Wait for the forecast to finish.' };
    if (data?.syncRequired) return { reason: 'This campaign has no synced terraforming data.', action: 'Save in Aurora, select Sync in GEA, then choose the body and select Calculate plan.' };
    if (!data && failed) return { reason: notice, action: 'Select Try again under Choose a world.' };
    if (!data?.body) return { reason: 'Choose a world to forecast its terrain.', action: 'Select a System, Star and Body under Choose a world.' };
    if (invalid) {
      if (invalid.name === 'targetCost' && invalid.validity.valueMissing && !invalid.validity.badInput) {
        return { reason: 'Maximum colony cost is empty.', action: 'Enter a maximum colony cost from 0 to 100, then select Calculate plan.' };
      }
      const label = invalid.labels?.[0]?.querySelector('span')?.textContent || 'A planning target';
      return { reason: `${label} needs a valid value.`, action: `${invalid.validationMessage} Then select Calculate plan.` };
    }
    if (calculationError) return { reason: calculationError, action: 'Select Calculate plan to try again.' };
    if (!result) return { reason: 'This world has no calculated forecast yet.', action: 'Set your planning targets and select Calculate plan.' };
    if (!currentResult()) return { reason: 'The planning inputs have changed since the last calculation.', action: 'Select Calculate plan to check the new conditions.' };
    return {
      reason: terrain?.reason || result.plan?.details || 'No terrain choices are available for these conditions.',
      action: terrain?.action || 'Review the forecast limits, change a target or select another Body, then select Calculate plan.',
    };
  }

  function terrainPanel() {
    const invalid = root.querySelector('[data-terraform-field]:invalid');
    const matchesInputs = currentResult() && !invalid && !calculationError && busy !== 'loading' && busy !== 'plan';
    const terrain = matchesInputs ? result.plan?.terrain : null;
    const choices = terrain?.options ?? [];
    const selected = choices.find(item => String(item.id) === result?.selectedTerrainId);
    const blocked = choices.length ? null : terrainUnavailable(terrain, invalid);
    return `<section class="widget terraform-terrain" aria-labelledby="terraform-terrain-heading">
      <div class="terraform-terrain-selection">
      <header class="widget-header">${icon('planet', 19)}<h2 id="terraform-terrain-heading">Final terrain (optional)</h2></header>
      ${terrain?.currentTerrain ? `<p class="terraform-form-note">Aurora currently records <strong>${escape(terrain.currentTerrain)}</strong>.</p>` : ''}
      ${blocked ? `<div class="terraform-terrain-status" id="terraform-terrain-help" role="status" aria-atomic="true">
        <p data-terrain-reason>${escape(blocked.reason)}</p><p data-terrain-action><strong>Next step</strong> ${escape(blocked.action)}</p></div>` :
        `<p class="terraform-form-note" id="terraform-terrain-help">${escape(terrain.reason || 'Choose a terrain to see the environmental settings that support it on this world.')}</p>`}
      <label class="form-field terraform-preference"><span>Terrain type</span>
        <select data-terraform-terrain aria-describedby="terraform-terrain-help" aria-controls="terraform-terrain-guidance" ${blocked ? 'disabled' : ''}>
          ${optionsMarkup(choices, selected?.id, blocked ? 'Terrain unavailable' : 'Choose a terrain type')}
        </select></label>
      <p class="terraform-terrain-description" data-terraform-terrain-description role="status">${escape(selected?.description || '')}</p></div>
      <section class="terraform-terrain-guidance" id="terraform-terrain-guidance" aria-labelledby="terraform-terrain-guidance-heading" ${selected ? '' : 'hidden'}>
        ${terrainGuidanceMarkup(selected, result?.plan?.steps)}</section>
    </section>`;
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
    root.querySelector('[data-terraform-results]').innerHTML = planMarkup(result, !currentResult(), busy, sorts) + terrainPanel() + artisticPanel();
  }

  function draw() {
    if (!root) return;
    const body = data?.body;
    const capacity = data?.capacity ?? body?.capacity;
    const orders = activeOrdersMarkup(capacity?.orders ?? body?.activeOrders ?? [body?.activeOrder]);
    const colonies = capacity?.colonies || [];
    const operating = colonies.find(item => String(item.colonyId) === fields.operatingColonyId) ??
      colonies.find(item => item.colonyId === capacity?.operatingColonyId);
    const savedGroundCount = operating?.groundFacilityCount ?? (capacity && !data?.syncRequired && !colonies.length ? 0 : null);
    const colonyOptions = colonies.map(item => ({ id: item.colonyId, label: item.name || 'Colony #' + item.colonyId }));
    const turnLength = capacity?.constructionTurnDays;
    const turnPlaceholder = Number.isFinite(turnLength) ? precise(turnLength) : 'Use synced timing';
    const waterMode = lore ? 'Cold and warm water stages use a fleet alarm.' :
      'Water stages use Aurora’s automatic pressure cutoff when it can reach the target.';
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
        ${!data?.syncRequired && (data?.capacitySyncRequired || body?.capacitySyncRequired) ?
          '<p class="terraform-form-note">Select Sync to refresh the workforce and command breakdown, standard facility output and site modifiers.</p>' : ''}
        ${body ? `<div class="terraform-body-meta"><strong>${escape(body.name)}</strong>
          <span>${escape([body.speciesName || data.speciesName, synced].filter(Boolean).join(' · '))}</span></div>
          ${selectedBodyCost(body)}${body.terraformingReason ? `<p class="terraform-form-note">${escape(body.terraformingReason)}</p>` : ''}
          ${orders}${capacityMarkup(body, capacity, operating, openCapacityDetails, sorts)}` : ''}
        ${busy === 'loading' ? '<p role="status" class="terraform-form-note">Reading the synced world data.</p>' : ''}
        <form data-terraform-form>
          <fieldset id="terraform-targets" tabindex="-1" ${busy || !body || data.syncRequired ? 'disabled' : ''}><div class="terraform-grid-two">
            ${numericField('targetCost', 'Maximum colony cost', fields.targetCost, 0, 100, { required: true })}
            ${numericField('targetHydro', 'Target water coverage (%)', fields.targetHydro, 0, 100, { placeholder: 'Automatic' })}
            ${numericField('targetTemperatureC', 'Ideal final temperature (°C)', fields.targetTemperatureC, -273.15, 2000,
              { placeholder: 'Optional' })}
            <label class="form-field"><span>Orbital planning basis</span>
              <select name="orbitMode" data-terraform-field="orbitMode">${optionsMarkup(orbitChoices, fields.orbitMode)}</select></label>
          </div>
          ${body ? `<div class="terraform-grid-two">
            ${numericField('constructionTurnDays', 'Planned turn length (days)', fields.constructionTurnDays, 1 / 86400, 3650,
              { placeholder: turnPlaceholder })}
            ${colonyOptions.length > 1 ? `<label class="form-field"><span>Colony running the order</span>
              <select name="operatingColonyId" data-terraform-field="operatingColonyId">${optionsMarkup(colonyOptions,
                fields.operatingColonyId, capacity?.operatingColonyName || 'Use synced selection')}</select></label>` : ''}
          </div>${cycleNote(capacity)}
          <div class="terraform-ground-control">
            <label class="form-field"><span>Planned ground facilities (optional)</span>
              <input type="number" name="plannedGroundFacilities" data-terraform-field="plannedGroundFacilities"
                value="${escape(fields.plannedGroundFacilities)}" min="0" max="${Number.MAX_SAFE_INTEGER}" step="1"
                placeholder="Use saved workforce" aria-describedby="terraform-ground-help"></label>
            <p id="terraform-ground-help" class="terraform-form-note">
              ${Number.isFinite(savedGroundCount) ? `<strong>${precise(savedGroundCount)} ground ${savedGroundCount === 1 ? 'facility' : 'facilities'} in the save.</strong> ` : ''}
              Enter the total number of standard terraforming facilities to model at full staffing.
              Leave blank to use the saved workforce, or enter 0 to use orbital terraformers alone.</p>
          </div>` : ''}</fieldset>
          <div class="terraform-actions"><button type="submit" class="button button-primary" data-terraform-calculate
            ${busy || !body || data.syncRequired ? 'disabled' : ''}>${icon('terraforming', 16)}
            <span>${busy === 'plan' ? 'Calculating…' : 'Calculate plan'}</span></button>
            <label class="check-line"><input type="checkbox" data-terraform-lore ${lore ? 'checked' : ''} ${busy ? 'disabled' : ''}>
              Enable lore, fleet alarms, reports and artwork</label></div>
          ${body ? `<p class="terraform-form-note">${waterMode}</p>` : ''}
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
    calculationError = '';
    notice = '';
    failed = false;
    draw();
    try {
      const update = await request('terraforming', next);
      if (!root || attempt !== sequence) return;
      if (data?.body?.bodyId !== update.body?.bodyId) {
        savedReport = selectedArtwork = null;
        fields.operatingColonyId = '';
        fields.plannedGroundFacilities = '';
        openCapacityDetails.clear();
        sorts.clear();
      } else if (fields.operatingColonyId && !update.capacity?.colonies?.some(item => String(item.colonyId) === fields.operatingColonyId)) {
        fields.operatingColonyId = '';
        fields.plannedGroundFacilities = '';
      } else if (!fields.operatingColonyId && data?.capacity?.operatingColonyId !== update.capacity?.operatingColonyId) {
        fields.plannedGroundFacilities = '';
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
    calculationError = '';
    notice = '';
    failed = false;
    draw();
    try {
      const update = await request('calculateTerraforming', scenario);
      if (!root || attempt !== sequence) return;
      const previousTerrain = result?.selectedTerrainId;
      const stillEligible = update.plan?.terrain?.options?.some(item => String(item.id) === previousTerrain);
      result = { ...update, selectedTerrainId: stillEligible ? previousTerrain : '' };
      signature = JSON.stringify(scenario);
    } catch (problem) {
      if (!root || attempt !== sequence) return;
      notice = problem?.message || 'The plan could not be calculated.';
      calculationError = notice;
      failed = true;
    }
    busy = '';
    draw();
    if (focus === 'lore') root.querySelector('[data-terraform-lore]')?.focus({ preventScroll: true });
    else if (focus) root.querySelector('#terraform-plan-heading')?.focus();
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
    if (control.matches('[data-terraform-terrain]')) {
      if (control.disabled || !currentResult()) return;
      const selected = result.plan?.terrain?.options?.find(item => String(item.id) === control.value);
      result.selectedTerrainId = selected ? String(selected.id) : '';
      root.querySelector('[data-terraform-terrain-description]').textContent = selected?.description || '';
      const guidance = root.querySelector('#terraform-terrain-guidance');
      guidance.innerHTML = terrainGuidanceMarkup(selected, result.plan?.steps);
      guidance.hidden = !selected;
      return;
    }
    if (control.matches('[data-terraform-lore]')) {
      const recalculate = currentResult();
      lore = control.checked;
      if (recalculate) void calculate('lore');
      else {
        draw();
        root.querySelector('[data-terraform-lore]')?.focus();
      }
      return;
    }
    if (control.matches('select[data-terraform-field]')) {
      edit(event);
      if (control.name === 'operatingColonyId') {
        draw();
        root.querySelector('[name="operatingColonyId"]')?.focus();
      }
      return;
    }
    const index = idFields.indexOf(control.dataset.terraformScope);
    if (index === -1) return;
    result = savedReport = selectedArtwork = null;
    fields.operatingColonyId = '';
    const next = Object.fromEntries(idFields.slice(0, index).map(key => [key, scope[key]]));
    if (control.value !== '') next[idFields[index]] = Number(control.value);
    void load(next);
  }

  function edit(event) {
    const control = event.target;
    if (control.matches('[data-terraform-field]')) {
      if (control.name === 'operatingColonyId' && fields.operatingColonyId !== control.value) fields.plannedGroundFacilities = '';
      fields[control.name] = control.value;
      calculationError = '';
      redrawResults();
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
    const heading = event.target.closest('[data-table-sort]');
    if (heading) {
      sortTable(heading);
      return;
    }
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

  function sortTable(heading) {
    const { tableSort: key, tableSortScope: id } = heading.dataset;
    const next = nextSort(sorts.get(id), key);
    const table = heading.closest('table');
    if (!table) return;
    const capacity = data?.capacity ?? data?.body?.capacity;
    const plan = result?.plan;
    const projected = hasProjection(plan) ? plan.projected : null;
    const colony = capacity?.colonies?.find(item => `colony-${item.colonyId}` === id);
    let contents;
    if (colony) contents = facilityContents(colony.groundInstallations, id, next);
    else if (id === 'forecast' && plan) contents = forecastContents(plan, projected, forecastAtPoint(plan, projected), next);
    else if (id === 'current-gases' && plan?.current?.gases) contents = gasContents(plan.current.gases, id, next);
    else if (id === 'projected-gases' && projected?.gases) contents = gasContents(projected.gases, id, next);
    if (!contents) return;
    sorts.set(id, next);
    table.innerHTML = contents;
    table.querySelector('[aria-sort] [data-table-sort]')?.focus({ preventScroll: true });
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
        if (event.target.isConnected && event.target.matches('[data-terraform-open]')) {
          openCapacityDetails.set(event.target.dataset.terraformOpen, event.target.open);
        }
      }, { capture: true, signal: listeners.signal });
    }
    if (changedCampaign) {
      scope = {};
      data = result = savedReport = selectedArtwork = null;
      fields = { ...defaultFields };
      creativeFields = {};
      lore = false;
      openCapacityDetails.clear();
      sorts.clear();
    }
    const recalculate = changedRevision && !changedCampaign && !start && currentResult();
    revision = nextRevision;
    campaignKey = nextCampaign;
    if (start && start.bodyId !== scope.bodyId) {
      result = savedReport = selectedArtwork = null;
      fields.operatingColonyId = '';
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
