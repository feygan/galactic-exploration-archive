import { escapeText as e, icon } from './views.js';
import { commanderLink } from './commanders.js';
import { nextSort, sortHeader, sortRows } from './table-sort.js';

const listPageSize = 60;
const detailPageSize = 30;
const numberFormat = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });
const nameOrder = new Intl.Collator('en-GB', { sensitivity: 'base', numeric: true });
const gameCalendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });
const localCalendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const tabs = [
  { key: 'overview', label: 'Overview' },
  { key: 'movementOrders', label: 'Movement orders', count: 'movementOrderCount' },
  { key: 'standingOrders', label: 'Standing orders', count: 'standingOrderCount' },
  { key: 'formationOrders', label: 'Formation orders', count: 'formationOrderCount' },
  { key: 'roster', label: 'Ship roster', count: 'shipCount' },
];
const rosterColumns = {
  name: ship => ship.name,
  class: ship => ship.className,
  commander: ship => ship.commanderName,
};

function counts(number, singular, plural = singular + 's') {
  return Number.isFinite(number) ? numberFormat.format(number) + ' ' + (number === 1 ? singular : plural) : '';
}

function measure(value, unit) {
  return Number.isFinite(value) ? numberFormat.format(value) + unit : '';
}

function level(value, capacity, unit = '') {
  return [measure(value, unit), measure(capacity, unit)].filter(Boolean).join(' / ');
}

function dateLabel(value, formatter) {
  if (!value) return '';
  const raw = String(value);
  const date = new Date(raw);
  return Number.isNaN(date.getTime()) ? raw : formatter.format(date);
}

function groupName(node) {
  if (node.kind === 'command') return 'Command';
  return node.fleetKind === 'subfleet' ? 'Sub-fleet' : 'Fleet';
}

function groupDescription(node) {
  const group = groupName(node);
  return node.civilianShipping ? group + ' · Civilian shipping' : group;
}

function groupIcon(node, size = 16) {
  return icon(node.kind === 'command' ? 'naval' : 'fleet', size);
}

function orderedNodes(left, right) {
  return left.kind.localeCompare(right.kind) || nameOrder.compare(left.name, right.name) || nameOrder.compare(left.key, right.key);
}

function buildHierarchy(data) {
  const nodes = new Map();
  for (const command of data.commands ?? []) {
    const key = 'command:' + command.commandId;
    nodes.set(key, { ...command, key, kind: 'command', parent: 'command:' + command.parentCommandId, children: [] });
  }
  for (const fleet of data.fleets ?? []) {
    const key = String(fleet.fleetId);
    nodes.set(key, { ...fleet, key, kind: 'fleet', parent: fleet.parentFleetId, children: [] });
  }
  for (const node of nodes.values()) {
    if (!nodes.has(node.parent)) {
      const command = 'command:' + node.commandId;
      node.parent = node.kind === 'fleet' && nodes.has(command) ? command : null;
    }
    node.searchText = [node.name, node.locationName, node.systemName, node.commanderName, node.commandType,
      node.commandAbbreviation, node.shippingLineName]
      .filter(Boolean).join(' ').toLocaleLowerCase('en-GB');
  }

  const visited = new Set();
  for (const node of nodes.values()) {
    const chain = new Set();
    let current = node;
    while (current && !visited.has(current.key)) {
      if (chain.has(current.key)) {
        current.parent = null;
        break;
      }
      chain.add(current.key);
      current = nodes.get(current.parent);
    }
    for (const key of chain) visited.add(key);
  }

  const roots = [];
  const ordered = [...nodes.values()].sort(orderedNodes);
  for (const node of ordered) {
    (nodes.get(node.parent)?.children ?? roots).push(node);
  }
  return { nodes, roots, ordered };
}

function lineage(model, node) {
  const trail = [];
  for (let current = node; current; current = model.nodes.get(current.parent)) trail.push(current);
  return trail.reverse();
}

function* expandedRows(nodes, expanded) {
  const pending = nodes.map(node => ({ node, depth: 0 })).reverse();
  while (pending.length) {
    const row = pending.pop();
    yield row;
    if (!expanded.has(row.node.key)) continue;
    for (let i = row.node.children.length - 1; i >= 0; i--) {
      pending.push({ node: row.node.children[i], depth: row.depth + 1 });
    }
  }
}

function rowMeta(node) {
  if (node.kind === 'command') return [node.rankAbbreviation, node.locationName || node.systemName].filter(Boolean).join(' · ');
  return [node.locationName || node.systemName, counts(node.shipCount, 'ship'),
    node.civilianShipping ? 'Civilian shipping' : ''].filter(Boolean).join(' · ');
}

function treeRow({ node, depth }, model, expanded, selected, searching) {
  const open = expanded.has(node.key);
  const path = searching ? lineage(model, node).slice(0, -1).map(item => item.name).join(' / ') : '';
  const meta = rowMeta(node);
  return '<li class="naval-tree-row" data-depth="' + Math.min(depth, 6) + '">'
    + (node.children.length && !searching
      ? '<button type="button" class="naval-expand" data-naval-action="toggle" data-naval-key="' + e(node.key)
        + '" aria-expanded="' + open + '" aria-label="' + (open ? 'Collapse ' : 'Expand ') + e(node.name) + '">'
        + icon('chevron', 14) + '</button>'
      : '<span class="naval-expand-spacer" aria-hidden="true"></span>')
    + '<button type="button" class="naval-tree-button" data-naval-action="select" data-naval-key="' + e(node.key)
      + '" aria-label="' + e(node.name + ' · ' + groupDescription(node)) + '"' + (selected === node.key ? ' aria-current="true"' : '') + '>'
    + '<span class="naval-branch-icon" data-kind="' + node.kind + '">' + groupIcon(node) + '</span>'
    + '<span class="naval-tree-text"><strong>' + e(node.name) + '</strong>'
    + (path ? '<small class="naval-tree-path">' + e(path) + '</small>' : '')
    + (meta ? '<small>' + e(meta) + '</small>' : '') + '</span></button></li>';
}

function fact(label, value, commanderId) {
  return value ? '<div><dt>' + e(label) + '</dt><dd>' + commanderLink(value, commanderId) + '</dd></div>' : '';
}

function factsMarkup(facts) {
  return facts ? '<dl class="naval-facts">' + facts + '</dl>' : '';
}

function availableLocation(node) {
  const location = node.locationName || node.systemName;
  if (!location) return '';
  if (node.locationName && node.systemName && node.locationName !== node.systemName) return location + ' · ' + node.systemName;
  return location;
}

function locationLink(node) {
  return node.systemId == null || !node.systemName ? '' :
    '<button type="button" class="button button-text naval-system-link" data-naval-action="system">'
    + icon('system', 16) + '<span>Open ' + e(node.systemName) + ' in System Explorer</span></button>';
}

function breadcrumb(model, node) {
  const trail = lineage(model, node);
  if (trail.length < 2) return '';
  return '<nav class="naval-breadcrumb" aria-label="Command path"><ol>'
    + trail.map(item => item === node ? '<li aria-current="location">' + e(item.name) + '</li>'
      : '<li><button type="button" data-naval-action="select" data-naval-key="' + e(item.key) + '">'
        + e(item.name) + '</button></li>').join('')
    + '</ol></nav>';
}

function detailHeader(node) {
  return '<header class="naval-detail-heading">'
    + '<span class="naval-detail-icon" data-kind="' + node.kind + '">' + groupIcon(node, 25) + '</span>'
    + '<div><span class="naval-detail-kind">' + e(groupDescription(node)) + '</span>'
    + '<h2 id="naval-selection-heading" tabindex="-1">' + e(node.name) + '</h2></div></header>';
}

function fleetActions() {
  return '<div class="naval-fleet-actions">'
    + '<button type="button" class="button" data-naval-action="fleet-reports">' + icon('reports', 16) + '<span>Fleet reports</span></button>'
    + '<button type="button" class="button button-text" data-naval-action="fleet-artwork">' + icon('image', 16) + '<span>Fleet artwork</span></button></div>';
}

function subordinateList(node, limit) {
  if (!node.children.length) return '';
  return '<div class="naval-subordinates"><h3>Direct subordinates <span>' + numberFormat.format(node.children.length) + '</span></h3>'
    + '<ul>' + node.children.slice(0, limit).map(child =>
      '<li><button type="button" class="naval-child" data-naval-action="select" data-naval-key="' + e(child.key) + '">'
      + '<span class="naval-branch-icon" data-kind="' + child.kind + '">' + groupIcon(child) + '</span>'
      + '<span><strong>' + e(child.name) + '</strong><small>' + e(rowMeta(child) || groupName(child)) + '</small></span>'
      + icon('chevron', 15) + '</button></li>').join('') + '</ul>'
    + detailMore(node.children.length, limit) + '</div>';
}

function commandMarkup(node, limit) {
  const totals = { command: 0, fleet: 0 };
  const pending = [...node.children];
  while (pending.length) {
    const current = pending.pop();
    totals[current.kind]++;
    for (const child of current.children) pending.push(child);
  }
  const commander = [node.commanderRankName, node.commanderName].filter(Boolean).join(' ');
  return factsMarkup(
    fact('Headquarters', availableLocation(node))
    + fact('Command type', node.commandType)
    + fact('Minimum rank', node.rankName || node.rankAbbreviation)
    + fact('Commander', commander, node.commanderId)
    + fact('Assignment priority', measure(node.commandPriority, ''))
    + fact('Automatic assignment', node.autoAssign == null ? '' : node.autoAssign ? 'Enabled' : 'Disabled')
    + fact('Assignment bonuses', node.assignmentBonuses?.join(', '))
    + fact('Subordinate commands', numberFormat.format(totals.command))
    + fact('Fleets and sub-fleets', numberFormat.format(totals.fleet)),
  ) + locationLink(node) + subordinateList(node, limit);
}

function fleetOverview(node, fleet, detail, coverage, limit) {
  const nextOrder = detail.movementOrders?.[0];
  const nextDestination = nextOrder ? [nextOrder.destination, nextOrder.action].filter(Boolean).join(' · ') : '';
  const facts = fact('Location', availableLocation(fleet))
    + fact('Shipping line', fleet.shippingLineName)
    + fact('Commander', [fleet.commanderRankName, fleet.commanderName].filter(Boolean).join(' '), fleet.commanderId)
    + fact('Speed', measure(fleet.speedKmS, ' km/s'))
    + fact('Fuel', level(fleet.fuelLitres, fleet.fuelCapacityLitres, ' L'))
    + fact('Maintenance supplies', level(fleet.maintenanceSupplies, fleet.maintenanceCapacity))
    + fact('Cargo capacity', measure(fleet.cargoCapacityTons, ' t'))
    + fact('Crew', measure(fleet.crewCount, ''))
    + fact('Build cost', measure(fleet.buildCost, ' BP'))
    + fact('Training', fleet.training ? 'Enabled' : '')
    + fact('Ships', measure(fleet.shipCount, ''))
    + fact('Queued movement orders', coverage.movementOrders ? measure(fleet.movementOrderCount, '') : '')
    + fact('Next movement order', nextOrder?.description || nextDestination);
  return factsMarkup(facts) + locationLink(fleet) + subordinateList(node, limit)
    || '<p class="naval-empty">Fleet statistics are unavailable in this snapshot.</p>';
}

function detailMore(length, limit) {
  return length > limit ? '<button type="button" class="button button-text naval-more" data-naval-action="detail-more">'
    + 'Show more (' + numberFormat.format(length - limit) + ' remaining)</button>' : '';
}

function rosterMarkup(list, limit, sort) {
  return '<div class="naval-table-scroll"><table class="naval-table"><thead><tr>'
    + sortHeader('Ship', 'name', sort) + sortHeader('Class', 'class', sort)
    + sortHeader('Commander', 'commander', sort) + '</tr></thead><tbody>'
    + sortRows(list, sort, rosterColumns).slice(0, limit).map(ship => {
      const commander = [ship.commanderRankAbbreviation, ship.commanderName].filter(Boolean).join(' ');
      const name = Number.isSafeInteger(ship.shipId) && ship.shipId > 0
        ? '<button type="button" class="naval-ship-link" data-naval-action="ship" data-naval-key="' + ship.shipId + '">'
          + e(ship.name) + icon('chevron', 13) + '</button>' : e(ship.name);
      return '<tr><th scope="row">' + name + '</th><td>' + e(ship.className || '-')
        + '</td><td>' + commanderLink(commander || '-', ship.commanderId) + '</td></tr>';
    }).join('')
    + '</tbody></table></div>' + detailMore(list.length, limit);
}

function ordersMarkup(list, limit, tab) {
  return '<ol class="naval-orders">' + list.slice(0, limit).map((order, index) => {
    const sequence = tab === 'movementOrders' ? 'Order ' + (order.sequence ?? index + 1) :
      tab === 'standingOrders' && order.sequence != null ? 'Priority ' + order.sequence : '';
    const delay = order.arrived && order.remainingDelaySeconds > 0 ? measure(order.remainingDelaySeconds, ' s remaining') : '';
    const detail = order.details || (!order.destination && order.description !== order.action ? order.description : '');
    const supplementary = [
      order.conditional ? 'Conditional' : '', order.ignored ? 'Suppressed' : '',
      delay, detail !== order.action && detail !== order.destination ? detail : '',
    ].filter(Boolean).join(' · ');
    return '<li>' + (sequence ? '<span class="naval-order-index">' + e(sequence) + '</span>' : '')
      + '<div><strong>' + e(order.action || 'Order') + '</strong>'
      + (order.destination && order.destination !== order.action ? '<p>' + e(order.destination) + '</p>' : '')
      + (supplementary ? '<small>' + e(supplementary) + '</small>' : '') + '</div></li>';
  }).join('') + '</ol>' + detailMore(list.length, limit);
}

function orderNotes(tab, fleet, inherited, model) {
  const movement = tab === 'movementOrders';
  if (!movement && tab !== 'standingOrders') return '';
  const parent = inherited ? model.nodes.get(fleet.rootFleetId) : null;
  const notes = [
    inherited ? 'Inherited from ' + (parent?.name || 'the parent fleet') + '.' : '',
    movement && fleet.cycleMoves ? 'The movement queue repeats.' : '',
    !movement && fleet.ignoreStandingOrders ? 'Standing orders are suppressed.' : '',
    !movement && fleet.ignoreConditionalOrders ? 'Conditional orders are suppressed.' : '',
  ].filter(Boolean).join(' ');
  return notes ? '<p class="naval-order-notes">' + e(notes) + '</p>' : '';
}

function fleetMarkup(model, node, detail, tab, limit, rosterSort) {
  const fleet = { ...node, ...detail.fleet };
  const coverage = detail.coverage ?? {};
  const active = tabs.find(item => item.key === tab);
  const items = detail[tab] ?? [];
  let content;
  if (tab === 'overview') content = fleetOverview(node, fleet, detail, coverage, limit);
  else if (items.length) content = tab === 'roster' ? rosterMarkup(items, limit, rosterSort) : ordersMarkup(items, limit, tab);
  else if (coverage[tab] === false) content = '<p class="naval-empty">This data is unavailable in the synced save.</p>';
  else content = '<p class="naval-empty">' + (tab === 'roster' ? 'No ships are listed for this fleet.' : 'No ' + active.label.toLowerCase() + ' are recorded.') + '</p>';
  return '<div class="naval-tabs" role="tablist" aria-label="Fleet details">'
    + tabs.map(item => {
      const selected = item.key === tab;
      const count = fleet[item.count];
      return '<button type="button" id="naval-tab-' + item.key + '" data-naval-action="tab" data-naval-tab="' + item.key + '"'
        + ' role="tab" aria-controls="naval-fleet-panel" aria-selected="' + selected + '" tabindex="' + (selected ? '0' : '-1') + '">'
        + e(item.label) + (Number.isFinite(count) ? '<span>' + numberFormat.format(count) + '</span>' : '') + '</button>';
    }).join('')
    + '</div><div class="naval-fleet-panel" id="naval-fleet-panel" role="tabpanel" aria-labelledby="naval-tab-' + tab
    + '" tabindex="0">' + orderNotes(tab, fleet, detail.movementAndStandingInherited, model) + content + '</div>';
}

function snapshotBar(data) {
  const gameDate = dateLabel(data.gameDate, gameCalendar);
  const syncedAt = dateLabel(data.syncedAt, localCalendar);
  const totals = [
    data.coverage?.commands === false ? '' : counts(data.commands?.length, 'command'),
    data.coverage?.fleets === false ? '' : counts(data.fleets?.length, 'fleet', 'fleets and sub-fleets'),
  ].filter(Boolean).join(' · ');
  const hiddenShipping = data.hiddenCivilianFleetCount > 0 ? counts(data.hiddenCivilianFleetCount, 'civilian fleet') + ' hidden' : '';
  return '<div class="naval-snapshot"><div>' + icon('naval', 22)
    + '<div><strong>' + (totals ? e(totals) : 'Naval snapshot') + '</strong>'
    + (gameDate ? '<span>In-game date ' + e(gameDate) + '</span>' : '') + '</div></div>'
    + (hiddenShipping ? '<span>' + e(hiddenShipping) + '</span>' : '')
    + (syncedAt ? '<span>' + icon('clock', 15) + 'Synced ' + e(syncedAt) + '</span>' : '') + '</div>';
}

function messageCard(title, text, action = '', error = false) {
  return '<section class="widget naval-message" role="' + (error ? 'alert' : 'status') + '">'
    + '<div class="widget-header">' + icon(error ? 'alert' : 'naval', 19) + '<h2>' + e(title) + '</h2></div>'
    + '<p>' + e(text) + '</p>' + action + '</section>';
}

export function createNavalView({ request, onOpenSystem, onOpenReport, onOpenArtwork, onOpenShip, onOpenCommander }) {
  let root, tree, detail, revision, campaignKey, showCivilianShipping, model, selected, pendingTargetKey;
  let indexSequence = 0, detailSequence = 0;
  let query = '', tab = 'overview', listLimit = listPageSize, detailLimit = detailPageSize;
  let rosterSort = null;
  let detailError = '';
  const expanded = new Set();
  const fleetDetails = new Map();

  function drawTree() {
    const tokens = query.trim().toLocaleLowerCase('en-GB').split(/\s+/).filter(Boolean);
    const searching = tokens.length > 0;
    const matches = searching ? model.ordered.filter(node => tokens.every(token => node.searchText.includes(token))) : null;
    const rows = matches ? matches.slice(0, listLimit).map(node => ({ node, depth: 0 })) : [];
    let more = matches ? matches.length > listLimit : false;
    if (!searching) {
      for (const row of expandedRows(model.roots, expanded)) {
        if (rows.length >= listLimit) {
          more = true;
          break;
        }
        rows.push(row);
      }
    }
    const scrollTop = tree.scrollTop;
    tree.innerHTML = (matches ? '<p class="naval-result-count" role="status">'
      + (counts(matches.length, 'result') || '') + '</p>' : '')
      + (rows.length ? '<ul class="naval-hierarchy-list">' + rows.map(row => treeRow(row, model, expanded, selected, searching)).join('') + '</ul>'
        : '<p class="naval-empty">No commands or fleets match this search.</p>')
      + (more ? '<button class="button button-text naval-more" type="button" data-naval-action="tree-more">Show more</button>' : '');
    tree.scrollTop = scrollTop;
  }

  function drawDetail() {
    const node = model.nodes.get(selected);
    if (!node) {
      detail.innerHTML = messageCard('Command and fleet details', 'Select a command or fleet in the command structure.');
      return;
    }
    let content;
    if (node.kind === 'command') content = commandMarkup(node, detailLimit);
    else if (detailError) content = '<p class="naval-empty" role="alert">' + e(detailError) + '</p>'
      + '<button type="button" class="button button-text" data-naval-action="detail-retry">Try again</button>';
    else if (fleetDetails.has(node.key)) content = fleetMarkup(model, node, fleetDetails.get(node.key), tab, detailLimit, rosterSort);
    else content = '<p class="naval-empty" role="status">Loading fleet details.</p>';
    const keepHeadingFocus = document.activeElement?.id === 'naval-selection-heading';
    detail.innerHTML = '<section class="widget naval-detail-card" aria-labelledby="naval-selection-heading">'
      + '<button type="button" class="button button-text naval-back" data-naval-action="browse">'
      + icon('back', 15) + '<span>Back to command structure</span></button>'
      + breadcrumb(model, node) + detailHeader(node) + (node.kind === 'fleet' ? fleetActions() : '') + content + '</section>';
    if (keepHeadingFocus) detail.querySelector('#naval-selection-heading')?.focus({ preventScroll: true });
  }

  async function loadFleet() {
    const node = model.nodes.get(selected);
    if (node?.kind !== 'fleet' || fleetDetails.has(selected)) return;
    const token = ++detailSequence;
    try {
      const data = await request('naval', { fleetId: node.fleetId });
      if (token !== detailSequence) return;
      if (data?.status !== 'ready' || !data.fleet) throw new Error('This fleet is unavailable in the current snapshot.');
      fleetDetails.set(node.key, data);
    } catch (failure) {
      if (token === detailSequence) detailError = failure?.message || 'Unable to read fleet details.';
    } finally {
      if (token === detailSequence) drawDetail();
    }
  }

  function showIndex(data) {
    if (data.status === 'syncRequired') {
      root.innerHTML = messageCard('Awaiting naval sync', 'Save your game in Aurora, then choose Sync to import this civilisation’s naval organisation.');
      return;
    }
    if (data.status !== 'ready') {
      root.innerHTML = messageCard('Naval data unavailable', 'The synced save has no supported naval organisation records.');
      return;
    }
    model = buildHierarchy(data);
    const unclassified = data.unclassifiedFleetCount > 0
      ? 'Some fleets have no recorded shipping-line status. Enable Show civilian shipping in Settings to view them.' : '';
    if (!model.nodes.size) {
      root.innerHTML = snapshotBar(data) + messageCard('No naval commands or fleets', unclassified ||
        'There are no commands or fleets to display for this civilisation.');
      return;
    }
    for (const key of expanded) {
      if (!model.nodes.has(key)) expanded.delete(key);
    }
    const missingPosting = pendingTargetKey && !model.nodes.has(pendingTargetKey);
    if (pendingTargetKey && !missingPosting) {
      selected = pendingTargetKey;
      tab = 'overview';
      expanded.add(selected);
    }
    pendingTargetKey = null;
    if (!model.nodes.has(selected)) {
      selected = model.roots[0]?.key;
      tab = 'overview';
      if (selected) expanded.add(selected);
    }
    for (const ancestor of lineage(model, model.nodes.get(selected)).slice(0, -1)) expanded.add(ancestor.key);
    root.innerHTML = snapshotBar(data)
      + '<div class="naval-layout"><section class="widget naval-tree" aria-labelledby="naval-tree-heading">'
      + '<div class="widget-header">' + icon('naval', 18) + '<h2 id="naval-tree-heading">Command structure</h2></div>'
      + '<label class="form-field naval-search"><span>Find a command or fleet</span>'
      + '<input type="search" data-naval-search spellcheck="false" autocomplete="off" placeholder="Name, location or commander" value="'
      + e(query) + '"></label>'
      + (data.coverage?.commands === false ? '<p class="naval-empty">Command records are unavailable.</p>' : '')
      + (data.coverage?.fleets === false ? '<p class="naval-empty">Fleet records are unavailable.</p>' : '')
      + (unclassified ? '<p class="naval-empty">' + e(unclassified) + '</p>' : '')
      + (missingPosting ? '<p class="naval-empty" role="status">This posting is unavailable in the current naval view.</p>' : '')
      + '<div class="naval-tree-body" data-naval-tree></div></section><div data-naval-detail></div></div>';
    tree = root.querySelector('[data-naval-tree]');
    detail = root.querySelector('[data-naval-detail]');
    drawTree();
    drawDetail();
    void loadFleet();
  }

  async function loadIndex() {
    const token = ++indexSequence;
    root.innerHTML = messageCard('Loading naval organisation', 'Reading the latest naval snapshot.');
    try {
      const data = await request('naval');
      if (token === indexSequence) showIndex(data);
    } catch (failure) {
      if (token !== indexSequence) return;
      const indexError = failure?.message || 'Unable to read naval organisation.';
      root.innerHTML = messageCard('Unable to load naval organisation', indexError,
        '<button type="button" class="button button-text" data-naval-action="index-retry">Try again</button>', true);
    }
  }

  function treeButton(action, key) {
    return [...tree.querySelectorAll('[data-naval-action="' + action + '"]')].find(button => button.dataset.navalKey === key);
  }

  function chooseNode(key, fromTree) {
    if (!model.nodes.has(key)) return;
    if (selected !== key) {
      selected = key;
      tab = 'overview';
      detailLimit = detailPageSize;
      detailError = '';
      detailSequence++;
      for (const item of lineage(model, model.nodes.get(key)).slice(0, -1)) expanded.add(item.key);
      drawTree();
      drawDetail();
      void loadFleet();
    }
    if (fromTree && !window.matchMedia('(max-width: 740px)').matches) treeButton('select', key)?.focus({ preventScroll: true });
    else detail.querySelector('#naval-selection-heading')?.focus();
  }

  function chooseTab(next) {
    tab = next;
    detailLimit = detailPageSize;
    drawDetail();
    detail.querySelector('#naval-tab-' + next)?.focus({ preventScroll: true });
  }

  function handleClick(event) {
    const heading = event.target.closest('button[data-table-sort]');
    if (heading && tab === 'roster' && detail.contains(heading)) {
      const key = heading.dataset.tableSort;
      if (!Object.hasOwn(rosterColumns, key)) return;
      const scrollLeft = detail.querySelector('.naval-table-scroll').scrollLeft;
      rosterSort = nextSort(rosterSort, key);
      drawDetail();
      detail.querySelector('.naval-table-scroll').scrollLeft = scrollLeft;
      detail.querySelector(`button[data-table-sort="${key}"]`)?.focus({ preventScroll: true });
      return;
    }
    const commander = event.target.closest('[data-commander-link]');
    if (commander) {
      onOpenCommander?.(Number(commander.dataset.commanderLink));
      return;
    }
    const button = event.target.closest('button[data-naval-action]');
    if (!button) return;
    const { navalAction: action, navalKey: key, navalTab: tabKey } = button.dataset;
    switch (action) {
      case 'select':
        chooseNode(key, tree.contains(button));
        break;
      case 'toggle':
        if (expanded.has(key)) expanded.delete(key);
        else expanded.add(key);
        drawTree();
        treeButton('toggle', key)?.focus({ preventScroll: true });
        break;
      case 'tree-more': {
        const firstNewRow = listLimit;
        listLimit += listPageSize;
        drawTree();
        tree.querySelectorAll('.naval-tree-button')[firstNewRow]?.focus();
        break;
      }
      case 'detail-more': {
        const firstNewRow = detailLimit;
        detailLimit += detailPageSize;
        drawDetail();
        const next = detail.querySelectorAll('.naval-child, .naval-orders li, tbody tr')[firstNewRow];
        if (next) {
          if (!next.matches('button')) next.tabIndex = -1;
          next.focus();
        }
        break;
      }
      case 'tab':
        chooseTab(tabKey);
        break;
      case 'system': {
        const node = model.nodes.get(selected);
        const systemId = fleetDetails.get(selected)?.fleet?.systemId ?? node.systemId;
        if (systemId != null) onOpenSystem?.(systemId);
        break;
      }
      case 'fleet-reports':
        onOpenReport?.(model.nodes.get(selected).fleetId);
        break;
      case 'fleet-artwork':
        onOpenArtwork?.('fleet', model.nodes.get(selected).fleetId);
        break;
      case 'ship':
        onOpenShip?.(Number(key));
        break;
      case 'index-retry':
        void loadIndex();
        break;
      case 'detail-retry':
        detailError = '';
        drawDetail();
        void loadFleet();
        break;
      case 'browse':
        (treeButton('select', selected) ?? root.querySelector('[data-naval-search]'))?.focus();
        break;
    }
  }

  function handleInput(event) {
    if (!event.target.matches('[data-naval-search]')) return;
    query = event.target.value;
    listLimit = listPageSize;
    tree.scrollTop = 0;
    drawTree();
  }

  function handleKeys(event) {
    if (!event.target.matches('[role="tab"]')) return;
    const index = tabs.findIndex(item => item.key === tab);
    const next = { ArrowLeft: (index + tabs.length - 1) % tabs.length, ArrowRight: (index + 1) % tabs.length,
      Home: 0, End: tabs.length - 1 }[event.key];
    if (next == null) return;
    event.preventDefault();
    chooseTab(tabs[next].key);
  }

  function unmount() {
    root?.removeEventListener('click', handleClick);
    root?.removeEventListener('input', handleInput);
    root?.removeEventListener('keydown', handleKeys);
    root = tree = detail = model = null;
    indexSequence++;
    detailSequence++;
  }

  function mount(element, { revision: nextRevision, campaignKey: nextCampaign, showCivilianShipping: nextShipping, targetKey } = {}) {
    if (element === root && nextRevision === revision && nextCampaign === campaignKey && nextShipping === showCivilianShipping && !targetKey) return;
    unmount();
    root = element;
    revision = nextRevision;
    showCivilianShipping = nextShipping;
    pendingTargetKey = targetKey;
    if (targetKey) query = '';
    if (nextCampaign !== campaignKey) {
      selected = null;
      query = '';
      tab = 'overview';
      rosterSort = null;
      expanded.clear();
      campaignKey = nextCampaign;
    }
    listLimit = listPageSize;
    detailLimit = detailPageSize;
    detailError = '';
    fleetDetails.clear();
    root.addEventListener('click', handleClick);
    root.addEventListener('input', handleInput);
    root.addEventListener('keydown', handleKeys);
    void loadIndex();
  }

  return { mount, unmount };
}
