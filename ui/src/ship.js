import { escapeText as e, icon } from './views.js';
import { commanderLink } from './commanders.js';
import { nextSort, sortHeader, sortRows } from './table-sort.js';

const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });
const gameCalendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const localCalendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const componentAccessors = {
  name: item => item.name,
  type: item => item.type,
  count: item => item.count,
  size: item => item.sizeTons,
  rating: item => item.rating,
};

function measure(value, unit = '') {
  return Number.isFinite(value) ? number.format(value) + unit : '';
}

function level(value, capacity, unit = '') {
  const current = measure(value, unit);
  return current ? [current, measure(capacity, unit)].filter(Boolean).join(' / ') : '';
}

function dateLabel(value, calendar = gameCalendar) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : calendar.format(date);
}

function button(action, label, symbol, kind = 'button-secondary') {
  return '<button class="button ' + kind + '" type="button" data-ship-action="' + action + '">'
    + icon(symbol, 16) + '<span>' + e(label) + '</span></button>';
}

function facts(entries) {
  return '<dl class="ship-facts">' + entries.map(([label, value, commanderId]) =>
    '<div><dt>' + e(label) + '</dt><dd>' + (value ? commanderLink(value, commanderId) : '<span>Unavailable</span>') + '</dd></div>').join('') + '</dl>';
}

function card(name, symbol, content, id, trailing = '') {
  return '<section class="widget ship-card" aria-labelledby="' + id + '"><header class="widget-header">'
    + icon(symbol, 18) + '<h3 id="' + id + '">' + name + '</h3>' + trailing + '</header>' + content + '</section>';
}

function compactName(parts) {
  return [...new Set(parts.filter(Boolean))].join(' · ');
}

function titleMarkup({ ship, design, gameDate, syncedAt }) {
  const date = [gameDate && 'In-game date ' + dateLabel(gameDate), syncedAt && 'Synced ' + dateLabel(syncedAt, localCalendar)]
    .filter(Boolean).join(' · ');
  return '<section class="ship-banner" aria-labelledby="ship-record-title"><div class="ship-banner-title">'
    + '<span class="ship-mark">' + icon('fleet', 26) + '</span><div><h2 id="ship-record-title">' + e(ship.name) + '</h2>'
    + '<p>' + e(compactName([design?.name || ship.className, design?.hullType])) + '</p>'
    + (date ? '<p class="ship-snapshot-date">' + e(date) + '</p>' : '') + '</div></div><div class="ship-toolbar">'
    + button('report', 'Ship reports', 'reports', 'button-primary') + button('artwork', 'Ship artwork', 'image')
    + (Number.isSafeInteger(design?.classId) ? button('class', 'Ship class', 'fleet') : '') + '</div></section>';
}

export function designCard(design) {
  if (!design) return card('Class design', 'fleet', '<p class="ship-muted">Class design data is unavailable in this save.</p>', 'ship-design-title');
  const armour = [measure(design.armourThickness), measure(design.armourWidth)].filter(Boolean).join(' × ');
  const jump = compactName([measure(design.jumpRating), measure(design.jumpDistanceKm, ' km')]);
  const category = design.commercial === true ? 'Commercial' : design.commercial === false ? 'Military' : '';
  const content = '<p class="ship-class-name">' + e(design.name) + '</p>' + facts([
    ['Hull type', compactName([design.hullType, design.hullAbbreviation])],
    ['Maintenance classification', category], ['Tonnage', measure(design.tonnage, ' t')],
    ['Design crew', measure(design.designCrew)], ['Build cost', measure(design.buildCost, ' BP')],
    ['Design speed', measure(design.speedKmS, ' km/s')], ['Fuel capacity', measure(design.fuelCapacityLitres, ' L')],
    ['Maintenance capacity', measure(design.maintenanceCapacity, ' MSP')], ['Cargo capacity', measure(design.cargoCapacityTons, ' t')],
  ]);
  const additional = [
    ['Engine power', measure(design.enginePower, ' EP')], ['Armour', armour], ['Shield strength', measure(design.shields)],
    ['Reactor power', measure(design.reactorPower)], ['Thermal signature', measure(design.thermalSignature)],
    ['Target cross-section', measure(design.crossSection)], ['Jump rating and distance', jump],
    ['Full-power range', measure(design.fullPowerRangeKm, ' km')], ['Full-power endurance', measure(design.fullPowerEnduranceDays, ' days')],
    ['Planned deployment', measure(design.plannedDeploymentMonths, ' mo')],
    ['Crew design efficiency', measure(design.crewDesignEfficiencyPercent, '%')],
    ['Control rating', measure(design.controlRating)], ['Damage control rating', measure(design.damageControlRating)],
    ['Colonist capacity', measure(design.colonistCapacity)],
    ['Troop capacity', measure(design.troopCapacity)], ['Hangar capacity', measure(design.hangarCapacityTons, ' t')],
    ['Active sensor strength', measure(design.activeSensorStrength)], ['EM sensor strength', measure(design.emSensorStrength)],
    ['Thermal sensor strength', measure(design.thermalSensorStrength)],
    ['Geological survey rating', measure(design.surveyGeological)], ['Gravitational survey rating', measure(design.surveyGravitational)],
  ].filter(([, value]) => value);
  return card('Class design', 'fleet', content + (additional.length
    ? '<details class="ship-extra"><summary>More design specifications</summary>' + facts(additional) + '</details>' : '')
    + notesMarkup('Class notes', design.notes), 'ship-design-title');
}

function notesMarkup(label, notes) {
  return notes ? '<details class="ship-extra"><summary>' + e(label) + '</summary><p class="ship-notes">'
    + e(notes) + '</p></details>' : '';
}

function damageMarkup(damage) {
  const damaged = damage?.components ?? [];
  const repairs = damage?.repairQueue ?? [];
  let observed = '<p class="ship-muted">Damage data is unavailable in this save.</p>';
  if (damage?.status === 'clear') observed = '<p class="ship-damage-status">' + icon('check', 16) + 'No damage recorded</p>';
  if (damage?.status === 'recorded') {
    observed = '<p class="ship-damage-status ship-damage-warning">' + icon('alert', 16) + 'Damage recorded</p>'
      + facts([['Armour damage', measure(damage.armourDamage)], ['Armour columns affected', measure(damage.armourColumns)]])
      + (damaged.length ? '<h4>Damaged components</h4><ul class="ship-damage-list">' + damaged.map(item => '<li>'
        + e([measure(item.count), item.name || 'Unidentified component'].filter(Boolean).join(' × ')) + '</li>').join('') + '</ul>' : '');
  }
  return observed + (repairs.length ? '<h4>Repair queue</h4><ol class="ship-damage-list">' + repairs.map(item => '<li>'
    + e(item.name || 'Unidentified component') + '</li>').join('') + '</ol>' : '');
}

function conditionCard(ship, design) {
  const location = compactName([ship.locationName, ship.systemName]);
  const content = facts([
    ['Fleet', ship.fleetName], ['Location', location], ['Hull number', measure(ship.hullNumber)],
    ['Commander', [ship.commanderRankName, ship.commanderName].filter(Boolean).join(' '), ship.commanderId],
    ['Crew', level(ship.currentCrew, design?.designCrew)], ['Fuel', level(ship.fuelLitres, design?.fuelCapacityLitres, ' L')],
    ['Maintenance supplies', level(ship.maintenanceSupplies, design?.maintenanceCapacity, ' MSP')],
    ['Current shields', level(ship.currentShields, design?.shields)], ['Crew morale', measure(ship.moralePercent, '%')],
    ['Commissioned', dateLabel(ship.commissionedDate)], ['Last overhaul', dateLabel(ship.lastOverhaulDate)],
    ...(ship.lastDamageDate ? [['Last recorded damage', dateLabel(ship.lastDamageDate)]] : []),
  ]);
  const openSystem = Number.isSafeInteger(ship.systemId) ? button('system', 'Open system', 'system', 'button-text') : '';
  return card('Ship condition', 'events', content + '<div class="ship-damage"><h4>Damage and repairs</h4>'
    + damageMarkup(ship.damage) + '</div>' + notesMarkup('Ship notes', ship.notes), 'ship-condition-title', openSystem);
}

function componentTableContents(components, sort, scope) {
  return '<thead><tr>' + sortHeader('Component', 'name', sort, { scope }) + sortHeader('Type', 'type', sort, { scope })
    + sortHeader('Fitted', 'count', sort, { scope }) + sortHeader('Size each', 'size', sort, { scope })
    + sortHeader('Rating', 'rating', sort, { scope }) + '</tr></thead><tbody>'
    + sortRows(components, sort, componentAccessors).map(item => '<tr><th scope="row">' + e(item.name || 'Unidentified component') + '</th>'
      + '<td>' + e(item.type || 'Unavailable') + '</td><td>' + e(measure(item.count) || 'Unavailable') + '</td>'
      + '<td>' + e(measure(item.sizeTons, ' t') || 'Unavailable') + '</td><td>'
      + e([item.ratingLabel, measure(item.rating)].filter(Boolean).join(' ') || 'Unavailable') + '</td></tr>').join('')
    + '</tbody>';
}

function componentTable(components, sort, scope) {
  return '<div class="ship-table-scroll"><table class="ship-components-table">'
    + componentTableContents(components, sort, scope) + '</table></div>';
}

export function componentsCard(components, coverage, sorting = {}) {
  const custom = components.filter(item => item.custom === true);
  const other = components.filter(item => item.custom !== true);
  let content = custom.length ? componentTable(custom, sorting.custom, 'custom')
    : '<p class="ship-muted">' + (coverage.components === false || coverage.componentNames === false
      ? 'Campaign-designed component information is unavailable in this save.' : 'No campaign-designed components are identified for this class.') + '</p>';
  if (other.length) content += '<details class="ship-extra"><summary>Other fitted components (' + number.format(other.length)
    + ')</summary>' + componentTable(other, sorting.other, 'other') + '</details>';
  return card('Campaign-designed components', 'settings', content, 'ship-components-title');
}

export function sortComponentTable(header, components, sorting) {
  const { tableSort: key, tableSortScope: scope } = header.dataset;
  if ((scope !== 'custom' && scope !== 'other') || !Object.hasOwn(componentAccessors, key)) return;
  const table = header.closest('table');
  const items = components.filter(item => (item.custom === true) === (scope === 'custom'));
  sorting[scope] = nextSort(sorting[scope], key);
  table.innerHTML = componentTableContents(items, sorting[scope], scope);
  table.querySelector(`[data-table-sort="${key}"]`)?.focus({ preventScroll: true });
}

export function createShipView({ request, onBack, onOpenReport, onOpenArtwork, onOpenSystem, onOpenClass, onOpenCommander }) {
  const componentSorting = {};
  let root, shipId, revision, record, backLabel;
  let sequence = 0;

  function drawMessage(title, detail, retry = false) {
    root.innerHTML = button('back', backLabel, 'back', 'button-text')
      + '<section class="widget ship-message" role="' + (retry ? 'alert' : 'status') + '">' + '<h2>' + e(title) + '</h2><p>'
      + e(detail) + '</p>' + (retry ? button('retry', 'Try again', 'refresh') : '') + '</section>';
  }

  async function load() {
    const token = ++sequence;
    record = null;
    drawMessage('Loading ship details', 'Reading the latest naval snapshot.');
    try {
      const data = await request('shipDetail', { shipId });
      if (token !== sequence) return;
      if (data?.status === 'syncRequired') {
        drawMessage('Awaiting ship details', 'Save your game in Aurora, then select Sync to import ship details.');
        return;
      }
      if (data?.status !== 'ready' || !data.ship) {
        drawMessage('Ship unavailable', 'This ship is unavailable in the current naval snapshot.');
        return;
      }
      record = data;
      root.innerHTML = button('back', backLabel, 'back', 'button-text') + titleMarkup(record)
        + '<div class="ship-detail-grid">' + designCard(record.design) + conditionCard(record.ship, record.design) + '</div>'
        + componentsCard(record.components ?? [], record.coverage ?? {}, componentSorting);
    } catch (error) {
      if (token === sequence) drawMessage('Unable to load the ship', error?.message || 'The Archive could not read these ship details.', true);
    }
  }

  function click(event) {
    const header = event.target.closest('[data-table-sort]');
    if (header) {
      if (record) sortComponentTable(header, record.components ?? [], componentSorting);
      return;
    }
    const commander = event.target.closest('[data-commander-link]');
    if (commander) {
      onOpenCommander?.(Number(commander.dataset.commanderLink));
      return;
    }
    const action = event.target.closest('[data-ship-action]')?.dataset.shipAction;
    if (action === 'back') onBack?.();
    if (action === 'retry') void load();
    if (action === 'report') onOpenReport?.(shipId);
    if (action === 'artwork') onOpenArtwork?.('ship', shipId);
    if (action === 'class' && Number.isSafeInteger(record?.design?.classId)) onOpenClass?.(record.design.classId);
    if (action === 'system' && Number.isSafeInteger(record?.ship.systemId)) onOpenSystem?.(record.ship.systemId);
  }

  function mount(element, { shipId: nextShip, revision: nextRevision, backLabel: nextLabel = 'Back to ship roster' }) {
    if (element === root && shipId === nextShip && revision === nextRevision && backLabel === nextLabel) return;
    unmount();
    root = element;
    shipId = nextShip;
    revision = nextRevision;
    backLabel = nextLabel;
    root.addEventListener('click', click);
    void load();
  }

  function unmount() {
    sequence++;
    root?.removeEventListener('click', click);
    root = record = null;
  }

  return { mount, unmount };
}
