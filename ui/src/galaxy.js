const svgNS = 'http://www.w3.org/2000/svg';
const clamp = (value, minimum, maximum) => Math.max(minimum, Math.min(maximum, value));
const hasXY = point => Number.isFinite(point?.x) && Number.isFinite(point?.y);
const escape = value => String(value ?? '').replace(/[&<>"']/g, character =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]);
const count = value => Number.isFinite(value) ? value.toLocaleString('en-GB') : '—';
const km = value => Number.isFinite(value) ? value.toLocaleString('en-GB', { maximumFractionDigits: 1 }) + ' km' : 'Unavailable';

const layers = {
  colonies: ['Colonies', 'colonies'],
  survey: ['Survey progress', 'survey'],
  minerals: ['Known minerals', 'minerals'],
  markers: ['Strategic markers', 'markers'],
  annotations: ['Annotations', 'annotations'],
};
const defaultLayers = { colonies: true, survey: true, minerals: false, markers: true, annotations: true };
const markerTypes = { custom: 'General', strategic: 'Strategic', logistics: 'Logistics', hazard: 'Hazard' };

function markerTypeOptions(savedKind) {
  const kind = savedKind || 'custom';
  const existing = Object.hasOwn(markerTypes, kind)
    ? '' : '<option value="' + escape(kind) + '" selected>Existing category</option>';
  return existing + Object.entries(markerTypes).map(([id, label]) =>
    '<option value="' + id + '"' + (id === kind ? ' selected' : '') + '>' + label + '</option>').join('');
}

const icons = {
  search: '<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 4 4"/>',
  layers: '<path d="m12 4 8 4-8 4-8-4 8-4Zm-8 8 8 4 8-4m-16 4 8 4 8-4"/>',
  fit: '<path d="M9 4H4v5m11-5h5v5m0 6v5h-5m-6 0H4v-5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  pin: '<path d="M8 5h8l-1 6 3 3v2H6v-2l3-3-1-6Zm4 11v5"/>',
  route: '<circle cx="6" cy="6" r="2"/><circle cx="18" cy="18" r="2"/><path d="M6 8v6a4 4 0 0 0 4 4h6"/>',
  target: '<circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4"/>',
  arrow: '<path d="M5 12h13m-5-5 5 5-5 5"/>',
  swap: '<path d="M4 8h15m-4-4 4 4-4 4M20 16H5m4-4-4 4 4 4"/>',
};

function icon(name) {
  return '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icons[name] + '</svg>';
}

function svgElement(tag, attributes = {}) {
  const element = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  return element;
}

function normaliseError(error) {
  return String(error?.message || 'The archive could not complete the operation.')
    .replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
}

function distanceSquared(first, second) {
  return (first.x - second.x) ** 2 + (first.y - second.y) ** 2;
}


function mapPositions(systems, connections, custom) {
  const saved = new Map(custom.filter(hasXY).map(position => [position.systemId, position]));
  const positions = new Map();
  const occupied = new Set([...saved.values()].map(position => position.x + ',' + position.y));
  const pending = [];
  const pointKey = position => position.x + ',' + position.y;
  for (const system of systems) {
    const stored = saved.get(system.systemId);
    const coordinate = stored || system;
    if (hasXY(coordinate) && (stored || !occupied.has(pointKey(coordinate)))) {
      const point = { systemId: system.systemId, x: coordinate.x, y: coordinate.y };
      positions.set(system.systemId, point);
      occupied.add(pointKey(point));
    } else {
      pending.push(system);
    }
  }

  const placed = [...positions.values()];
  const networkBounds = bounds(placed);
  const span = networkBounds ? Math.max(networkBounds.width, networkBounds.height) : 0;
  const gap = span ? span / Math.max(3, Math.sqrt(placed.length)) : 94;
  const hub = networkBounds ? { x: networkBounds.x, y: networkBounds.y } : { x: 0, y: 0 };
  const neighbours = new Map();
  for (const { fromSystemId, toSystemId } of connections) {
    if (!neighbours.has(fromSystemId)) neighbours.set(fromSystemId, new Set());
    if (!neighbours.has(toSystemId)) neighbours.set(toSystemId, new Set());
    neighbours.get(fromSystemId).add(toSystemId);
    neighbours.get(toSystemId).add(fromSystemId);
  }
  let disconnected = 0;
  for (const { systemId } of pending.sort((a, b) => a.systemId - b.systemId)) {
    const linked = [...(neighbours.get(systemId) || [])].map(id => positions.get(id)).filter(Boolean);
    const center = linked.length ? {
      x: linked.reduce((sum, point) => sum + point.x, 0) / linked.length,
      y: linked.reduce((sum, point) => sum + point.y, 0) / linked.length,
    } : hub;
    const start = linked.length ? 0 : disconnected++;
    const seed = (systemId % 997) * 2.39996323;
    let point;
    for (let attempt = 0; ; attempt++) {
      const ring = start + attempt;
      const radius = gap * Math.sqrt(ring + (linked.length || placed.length ? 1 : 0));
      const angle = seed + attempt * 2.39996323;
      point = { systemId, x: center.x + radius * Math.cos(angle), y: center.y + radius * Math.sin(angle) };
      if (placed.every(other => distanceSquared(point, other) >= (gap * 0.6) ** 2)) break;
    }
    positions.set(systemId, point);
    placed.push(point);
  }
  return positions;
}

function bounds(points) {
  if (!points.length) return null;
  let left = Infinity;
  let top = Infinity;
  let right = -Infinity;
  let bottom = -Infinity;
  for (const point of points) {
    left = Math.min(left, point.x);
    top = Math.min(top, point.y);
    right = Math.max(right, point.x);
    bottom = Math.max(bottom, point.y);
  }
  return { x: (left + right) / 2, y: (top + bottom) / 2, width: right - left, height: bottom - top };
}

function control(action, title, symbol, options = '') {
  return '<button type="button" class="galaxy-icon-button" data-galaxy-action="' + action + '" aria-label="' +
    title + '" title="' + title + '"' + options + '>' + icon(symbol) + '</button>';
}

function options(values, choice, placeholder) {
  return '<option value="">' + placeholder + '</option>' + values.map(({ value, label }) =>
    '<option value="' + escape(value) + '"' + (String(value) === String(choice) ? ' selected' : '') + '>' + escape(label) + '</option>').join('');
}

function formValue(value) {
  return value ? Number(value) : null;
}

function layoutMarkup() {
  return '<div class="galaxy-workspace">' +
    '<section class="galaxy-chart" aria-labelledby="galaxy-chart-heading">' +
      '<header class="galaxy-chart-header">' +
        '<div><h2 id="galaxy-chart-heading">Jump network</h2><p data-galaxy-counts aria-live="polite">Loading discovered systems…</p></div>' +
        '<div class="galaxy-header-tools">' +
          '<div class="galaxy-search">' +
            '<label>' + icon('search') + '<span class="galaxy-screen-reader">Find a system or planet</span>' +
              '<input type="search" data-galaxy-search placeholder="Find a system or planet" autocomplete="off" aria-controls="galaxy-search-results"></label>' +
            '<div class="galaxy-search-results" id="galaxy-search-results" data-galaxy-search-results hidden></div>' +
          '</div>' +
          '<details class="galaxy-layer-menu">' +
            '<summary class="galaxy-layer-button">' + icon('layers') + '<span>Layers</span></summary>' +
            '<div class="galaxy-layer-content">' +
              Object.entries(layers).map(([key, [label, symbol]]) =>
                '<label><input type="checkbox" data-galaxy-layer="' + key + '"><i class="galaxy-key ' + symbol + '" aria-hidden="true"></i><span>' + label + '</span></label>').join('') +
              '<label class="galaxy-filter" data-galaxy-mineral-filter hidden><span>Mineral</span><select data-galaxy-mineral aria-label="Mineral"></select></label>' +
            '</div>' +
          '</details>' +
        '</div>' +
      '</header>' +
      '<div class="galaxy-stage" data-galaxy-stage>' +
        '<svg class="galaxy-svg" aria-label="Discovered systems and jump connections" aria-describedby="galaxy-map-instructions" tabindex="0">' +
          '<g data-galaxy-world><g data-galaxy-edges aria-hidden="true"></g><g data-galaxy-nodes></g></g>' +
        '</svg>' +
        '<div class="galaxy-empty" data-galaxy-empty role="status">Loading galaxy map…</div>' +
        '<div class="galaxy-nav-tools" aria-label="Map controls">' +
          control('zoom-in', 'Zoom in', 'plus') + control('zoom-out', 'Zoom out', 'minus') + control('fit', 'Fit map to view', 'fit') +
        '</div>' +
        '<div class="galaxy-map-corner"><span class="galaxy-map-swatch"></span><span>Explored connection</span></div>' +
      '</div>' +
      '<footer class="galaxy-chart-footer">' +
        '<p id="galaxy-map-instructions" data-galaxy-guide>Drag the background to pan. Scroll to zoom.</p>' +
        '<div class="galaxy-layout-tools">' +
          '<span data-galaxy-zoom aria-label="Map zoom">100%</span>' +
          '<button type="button" class="galaxy-minor-button" data-galaxy-action="edit-layout" aria-pressed="false">' + icon('pin') + '<span>Move systems</span></button>' +
          '<button type="button" class="galaxy-minor-button" data-galaxy-action="reset-layout" hidden>Reset layout</button>' +
        '</div>' +
      '</footer>' +
    '</section>' +
    '<aside class="galaxy-inspector" aria-label="Map instruments">' +
      '<div class="galaxy-tabs" role="tablist" aria-label="Map instruments">' +
        '<button id="galaxy-tab-system" type="button" role="tab" data-galaxy-action="tab-system" aria-selected="true" aria-controls="galaxy-system-panel">' +
          icon('target') + 'System</button>' +
        '<button id="galaxy-tab-route" type="button" role="tab" data-galaxy-action="tab-route" aria-selected="false" aria-controls="galaxy-route-panel" tabindex="-1">' +
          icon('route') + 'Route planner</button>' +
      '</div>' +
      '<div id="galaxy-system-panel" role="tabpanel" aria-labelledby="galaxy-tab-system" data-galaxy-system></div>' +
      '<div id="galaxy-route-panel" role="tabpanel" aria-labelledby="galaxy-tab-route" data-galaxy-route hidden>' +
        '<form class="galaxy-route-form" data-galaxy-route-form>' +
          '<label><span>Start system</span><select required data-galaxy-endpoint="start" aria-label="Start system"></select></label>' +
          '<label class="galaxy-location"><span>Start location <small>Optional</small></span><select data-galaxy-location="start" aria-label="Start location"></select></label>' +
          '<button type="button" class="galaxy-minor-button galaxy-swap" data-galaxy-action="swap-route">' + icon('swap') + 'Swap endpoints</button>' +
          '<label><span>Destination system</span><select required data-galaxy-endpoint="end" aria-label="Destination system"></select></label>' +
          '<label class="galaxy-location"><span>Destination location <small>Optional</small></span><select data-galaxy-location="end" aria-label="Destination location"></select></label>' +
          '<div class="galaxy-route-actions"><button type="submit" class="button button-primary">' + icon('route') + 'Calculate route</button>' +
          '<button type="button" class="galaxy-minor-button" data-galaxy-action="clear-route" hidden>Clear</button></div>' +
        '</form>' +
        '<div class="galaxy-route-result" data-galaxy-route-result aria-live="polite"></div>' +
      '</div>' +
    '</aside>' +
    '<p class="galaxy-feedback" data-galaxy-feedback role="status" hidden></p>' +
  '</div>';
}


function nodeArtwork(system) {
  const group = svgElement('g', {
    class: 'galaxy-node', 'data-galaxy-node': system.systemId, tabindex: 0,
    role: 'button', 'aria-label': system.name, 'aria-pressed': false,
  });
  const art = svgElement('g');
  art.append(
    svgElement('circle', { r: 14, class: 'galaxy-hit' }),
    svgElement('circle', { r: 10, class: 'galaxy-halo' }),
    svgElement('circle', { r: 7.7, class: 'galaxy-orbit' }),
    svgElement('circle', { r: 4, class: 'galaxy-star' }),
    svgElement('rect', { x: -4, y: -4, width: 8, height: 8, class: 'galaxy-colony-shape' }),
    svgElement('path', { d: 'M0-5 4 0 0 5-4 0Z', class: 'galaxy-mineral-shape' }),
    svgElement('path', { d: 'M6.5-7.5V-16h8l-2.5 2.8 2.5 2.4H6.5', class: 'galaxy-marker-shape' }),
    svgElement('path', { d: 'M-16-8h6v5h-3l-2 2v-2h-1Z', class: 'galaxy-note-shape' }),
  );
  const label = svgElement('text', { x: 12, y: 4, class: 'galaxy-star-label' });
  label.textContent = system.name;
  const markerLabel = svgElement('text', { x: 12, y: 18, class: 'galaxy-marker-label' });
  const tooltip = svgElement('title');
  art.append(label, markerLabel);
  group.append(tooltip, art);
  return { group, art, markerLabel, tooltip };
}

function edgeKey(left, right) {
  return left < right ? left + '/' + right : right + '/' + left;
}

function endpointOptions(detail) {
  const coordinates = point => Number.isFinite(point.xKm) && Number.isFinite(point.yKm);
  return [
    ...(detail.bodies || []).filter(coordinates).map(item => ({ value: 'body:' + item.bodyId, label: item.name })),
    ...(detail.stars || []).filter(coordinates).map(item => ({ value: 'star:' + item.starId, label: item.name + ' (star)' })),
    ...(detail.jumpPoints || []).filter(item => item.charted && coordinates(item))
      .map(item => ({ value: 'jumpPoint:' + item.jumpPointId, label: item.name || 'Jump point ' + item.jumpPointId })),
  ];
}

function parseLocation(value) {
  if (!value) return null;
  const [kind, id] = value.split(':');
  return { kind, id: Number(id) };
}

function routeResult(result, error, loading) {
  if (loading) return '<p class="galaxy-route-message">Calculating physical route…</p>';
  if (error) return '<p class="galaxy-route-message galaxy-warning">' + escape(error) + '</p>';
  if (!result) return '<p class="galaxy-route-message">Distance is measured between known jump points and any selected locations.</p>';
  if (result.status === 'unreachable') return '<p class="galaxy-route-message galaxy-warning">No explored route connects these endpoints.</p>';

  const isUnavailable = result.status === 'distance_unavailable';
  const hasUnmeasuredAlternatives = result.status === 'measured_with_unknown_alternatives';
  const missing = result.omittedEndpoints || [];
  const hasMeasuredLegs = isUnavailable && (result.legs || []).some(leg => leg.type === 'sublight' && Number.isFinite(leg.distanceKm));
  const sameSystemIncomplete = missing.length && result.jumpCount === 0;
  const distanceLabel = isUnavailable ? 'Physical route distance' : sameSystemIncomplete ? 'In-system distance' :
    missing.length ? 'Distance excluding unspecified locations' : 'Total physical distance';
  const distance = sameSystemIncomplete ? null : result.distanceKm;
  const missingLabel = sameSystemIncomplete ? 'Specify both locations to calculate travel within this system.' :
    missing.length === 2 ? 'Start and destination travel within their systems is excluded.' :
    missing[0] === 'start' ? 'Travel from a starting location to the first jump point is excluded.' :
    'Travel from the final jump point to a destination location is excluded.';
  const summary = '<div class="galaxy-route-summary"><div><span>' + distanceLabel + '</span><strong>' + km(distance) +
    '</strong></div><div><span>Jumps</span><strong>' + count(result.jumpCount) + '</strong></div></div>';
  const notices = [
    isUnavailable ? 'One or more legs lack coordinates. The map shows the explored connections.' : '',
    hasMeasuredLegs ? 'Measured legs total ' + km(result.measuredDistanceKm) + '.' : '',
    hasUnmeasuredAlternatives ? 'This is the shortest measured route. Other explored paths include distances that could not be measured.' : '',
    !isUnavailable && missing.length ? missingLabel : '',
  ].filter(Boolean).map(message => '<p class="galaxy-route-message' + (isUnavailable || hasUnmeasuredAlternatives ? ' galaxy-warning' : '') + '">' + message + '</p>').join('');
  let jumpIndex = 0;
  const legs = (result.legs || []).map(leg => {
    const jump = leg.type === 'jump' ? result.crossings?.[jumpIndex++] : null;
    const details = (leg.from.name || 'Entry point') + ' → ' + (leg.to.name || 'Exit point');
    const name = jump ? jump.fromName + ' → ' + jump.toName : leg.systemName || 'In-system transit';
    return '<li><div><strong>' + escape(name) + '</strong><span>' + escape(details) + '</span></div><span>' +
      (leg.type === 'jump' ? '—' : km(leg.distanceKm)) + '</span></li>';
  }).join('');
  return summary + notices + (legs ? '<ol class="galaxy-route-legs" aria-label="Route legs">' + legs + '</ol>' : '');
}

export function createGalaxyView({ request, onOpenSystem }) {
  let root = null;
  let map = null;
  let positions = new Map();
  let nodeElements = new Map();
  let edgeElements = new Map();
  let systemsById = new Map();
  let bodiesBySystem = new Map();
  let controls = {};
  let resize = null;
  let currentRevision;
  let lastRevision;
  let refreshId = 0;
  let mountVersion = 0;
  let overlayRevision = 0;
  let mapWidth = 0;
  let mapHeight = 0;
  let fitScale = 1;
  let camera = null;
  let moveMode = false;
  let selectedId = null;
  let focusOnMount = null;
  let panel = 'system';
  let selectedMineral = null;
  let layoutSaved = false;
  let route = null;
  let routeError = '';
  let routeLoading = false;
  let routeId = 0;
  let pointer = null;
  let frame = 0;
  let persist = Promise.resolve();
  const endpoints = { start: { system: null, location: '' }, end: { system: null, location: '' } };
  const detailCache = new Map();

  function feedback(message, error = false) {
    if (!root) return;
    controls.feedback.textContent = message;
    controls.feedback.hidden = !message;
    controls.feedback.classList.toggle('galaxy-warning', error);
  }

  function saveSettings(patch) {
    const attempt = persist.then(() => request('mapSettings', patch));
    persist = attempt.catch(() => {});
    return attempt;
  }

  function showSearch() {
    const phrase = controls.search.value.trim().toLocaleLowerCase();
    const results = controls.searchResults;
    results.hidden = !phrase || !map;
    if (results.hidden) return;
    const bodyClasses = { 1: 'Planet', 2: 'Moon' };
    const systemResults = map.systems.filter(system => system.name.toLocaleLowerCase().includes(phrase)).slice(0, 8);
    const bodyResults = (map.bodies || []).filter(body => systemsById.has(body.systemId) &&
      body.name.toLocaleLowerCase().includes(phrase)).slice(0, 8);
    results.innerHTML = [
      systemResults.length ? '<h3>Systems</h3>' : '',
      ...systemResults.map(system => '<button type="button" data-galaxy-result="' + system.systemId + '"><strong>' +
        escape(system.name) + '</strong></button>'),
      bodyResults.length ? '<h3>Worlds</h3>' : '',
      ...bodyResults.map(body => '<button type="button" data-galaxy-result="' + body.systemId + '" data-galaxy-body="' + body.bodyId +
        '"><strong>' + escape(body.name) + '</strong><small>' +
        escape((bodyClasses[body.bodyClass] || 'Body') + ' · ' + systemsById.get(body.systemId).name) + '</small></button>'),
    ].join('') || '<p>No matching discovered systems or worlds.</p>';
  }

  function setTab(next, focus = false) {
    panel = next;
    for (const tab of ['system', 'route']) {
      const button = root.querySelector('#galaxy-tab-' + tab);
      button.setAttribute('aria-selected', String(tab === next));
      button.tabIndex = tab === next ? 0 : -1;
      controls[tab].hidden = tab !== next;
    }
    if (focus) root.querySelector('#galaxy-tab-' + next)?.focus();
  }

  function updateGuide() {
    controls.guide.textContent = moveMode ? 'Drag a system to move it. Focus a system and use the arrow keys to nudge.' :
      'Drag to pan. Scroll to zoom. Select a system to inspect it.';
    const toggle = root.querySelector('[data-galaxy-action="edit-layout"]');
    toggle.setAttribute('aria-pressed', String(moveMode));
    toggle.querySelector('span').textContent = moveMode ? 'Finish moving' : 'Move systems';
    toggle.disabled = !positions.size;
    root.querySelector('[data-galaxy-action="reset-layout"]').hidden = !layoutSaved;
    controls.svg.classList.toggle('is-moving-systems', moveMode);
  }

  function drawSystemPanel() {
    const system = systemsById.get(selectedId);
    if (!system) {
      controls.system.innerHTML = '<div class="galaxy-panel-empty">' + icon('target') +
        '<p>Select a system on the map or use search.</p></div>';
      return;
    }
    const neighbours = new Set();
    for (const link of map.connections) {
      if (link.fromSystemId === selectedId) neighbours.add(link.toSystemId);
      if (link.toSystemId === selectedId) neighbours.add(link.fromSystemId);
    }
    const names = [...neighbours].map(id => systemsById.get(id)).filter(Boolean).sort((a, b) => a.name.localeCompare(b.name));
    const mineralNames = (system.mineralIds || []).map(id => map.minerals.find(item => item.materialId === id)?.name).filter(Boolean);
    const marker = (map.mapSettings.markers || []).find(item => item.systemId === selectedId);
    const annotation = (map.mapSettings.annotations || []).find(item => item.systemId === selectedId);
    const galaxyDate = system.gameDate ? new Date(system.gameDate + (system.gameDate.length === 10 ? 'T00:00:00Z' : '')) : null;
    const date = galaxyDate && !Number.isNaN(galaxyDate.getTime())
      ? new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' }).format(galaxyDate) : '';
    const survey = system.gravitationalSurveyComplete == null ? 'Unavailable' : system.gravitationalSurveyComplete ? 'Complete' : 'Open';
    controls.system.innerHTML = '<div class="galaxy-selection">' +
      '<h3>' + escape(system.name) + '</h3>' +
      (date ? '<p class="galaxy-discovery">Discovered ' + escape(date) + '</p>' : '') +
      '<dl class="galaxy-facts">' +
        '<div><dt>Planets</dt><dd>' + count(system.knownPlanets) + '</dd></div>' +
        '<div><dt>Moons</dt><dd>' + count(system.knownMoons) + '</dd></div>' +
        '<div><dt>Colonies</dt><dd>' + count(system.colonyCount) + '</dd></div>' +
        '<div><dt>Geological surveys</dt><dd>' + count(system.surveyedBodies) + ' / ' + count(system.totalBodies) + '</dd></div>' +
        '<div><dt>Gravitational survey</dt><dd>' + survey + '</dd></div>' +
      '</dl>' +
      (mineralNames.length ? '<div class="galaxy-panel-line"><strong>Known minerals</strong><p>' + escape(mineralNames.join(' · ')) + '</p></div>' : '') +
      (names.length ? '<div class="galaxy-panel-line"><strong>Explored connections</strong><div class="galaxy-connected">' +
        names.map(item => '<button type="button" data-galaxy-select="' + item.systemId + '">' + escape(item.name) + '</button>').join('') + '</div></div>' : '') +
      '<button type="button" class="button button-primary galaxy-open" data-galaxy-action="open-system">Open system ' + icon('arrow') + '</button>' +
      '<div class="galaxy-route-shortcuts"><button type="button" class="galaxy-minor-button" data-galaxy-action="start-here">Set as start</button>' +
        '<button type="button" class="galaxy-minor-button" data-galaxy-action="end-here">Set as destination</button></div>' +
      '<details class="galaxy-annotations" data-galaxy-annotations>' +
        '<summary>' + icon('pin') + ' Marker and annotation</summary>' +
        '<form data-galaxy-marker-form><label><span>Marker label</span><input name="label" maxlength="80" value="' + escape(marker?.label) +
          '" placeholder="Enter marker label"></label><label><span>Marker category</span><select name="kind">' +
          markerTypeOptions(marker?.kind) + '</select></label><button type="submit" class="galaxy-minor-button">Save marker</button>' +
          (marker ? '<button type="button" class="galaxy-minor-button" data-galaxy-action="remove-marker">Remove marker</button>' : '') + '</form>' +
        '<form data-galaxy-annotation-form><label><span>Map annotation</span><textarea name="note" maxlength="4000" rows="3" placeholder="Enter annotation">' +
          escape(annotation?.note) + '</textarea></label><button type="submit" class="galaxy-minor-button">Save annotation</button>' +
          (annotation ? '<button type="button" class="galaxy-minor-button" data-galaxy-action="remove-annotation">Remove annotation</button>' : '') + '</form>' +
      '</details></div>';
  }

  function showRoute() {
    controls.routeResult.innerHTML = routeResult(route, routeError, routeLoading);
    controls.routeForm.querySelector('[type="submit"]').disabled = routeLoading || !map?.systems.length;
    root.querySelector('[data-galaxy-action="clear-route"]').hidden = !route && !routeError;
  }

  function endpointsChanged() {
    route = null;
    routeError = '';
    routeLoading = false;
    routeId++;
    showRoute();
    drawMapState();
  }


  function drawMapState() {
    const activeRoute = new Set(route?.systemIds || []);
    const activeEdges = new Set((route?.crossings || []).map(link => edgeKey(link.fromSystemId, link.toSystemId)));
    const settings = map?.mapSettings;
    if (!settings) return;
    const markers = new Map((settings.markers || []).map(marker => [marker.systemId, marker]));
    const annotations = new Map((settings.annotations || []).map(annotation => [annotation.systemId, annotation]));
    const visibleLayers = { ...defaultLayers, ...settings.layers };

    for (const [id, { group, markerLabel, tooltip }] of nodeElements) {
      const system = systemsById.get(id);
      const selected = id === selectedId;
      const marker = visibleLayers.markers ? markers.get(id) : null;
      const annotation = visibleLayers.annotations ? annotations.get(id) : null;
      group.setAttribute('tabindex', id === (selectedId ?? map.systems[0]?.systemId) ? 0 : -1);
      group.setAttribute('aria-pressed', String(selected));
      group.classList.toggle('is-selected', selected);
      group.classList.toggle('is-route', activeRoute.has(id));
      group.classList.toggle('has-colony', visibleLayers.colonies && system.colonyCount > 0);
      group.classList.toggle('has-survey', visibleLayers.survey && system.surveyedBodies > 0);
      group.classList.toggle('is-survey-complete', visibleLayers.survey && system.totalBodies > 0 && system.surveyedBodies === system.totalBodies);
      group.classList.toggle('has-minerals', visibleLayers.minerals && (system.mineralIds || []).some(id => selectedMineral === null || id === selectedMineral));
      group.classList.toggle('has-marker', Boolean(marker));
      group.classList.toggle('has-annotation', Boolean(annotation));
      const label = marker?.label || '';
      const kind = Object.hasOwn(markerTypes, marker?.kind) ? marker.kind : 'custom';
      const description = marker && label ? markerTypes[kind] + ' marker ' + label : label;
      group.dataset.markerKind = kind;
      markerLabel.textContent = label.length > 27 ? label.slice(0, 26) + '…' : label;
      tooltip.textContent = [system.name, description, annotation?.note].filter(Boolean).join('\n');
      group.setAttribute('aria-label', [system.name, description, annotation && 'Has annotation'].filter(Boolean).join(', '));
    }
    for (const [key, edge] of edgeElements) {
      edge.line.classList.toggle('is-route', activeEdges.has(key));
      edge.line.classList.toggle('is-selected', edge.left === selectedId || edge.right === selectedId);
      edge.arrow.classList.toggle('is-route', activeEdges.has(key));
    }
    controls.svg.classList.toggle('has-active-route', activeEdges.size > 0);
  }

  function positionNode(id) {
    const point = positions.get(id);
    const element = nodeElements.get(id);
    if (!point || !element) return;
    element.group.setAttribute('transform', 'translate(' + point.x + ' ' + point.y + ')');
  }

  function positionEdge(edge) {
    const start = positions.get(edge.left);
    const end = positions.get(edge.right);
    if (!start || !end) return;
    for (const [attribute, value] of Object.entries({ x1: start.x, y1: start.y, x2: end.x, y2: end.y })) {
      edge.line.setAttribute(attribute, value);
    }
    const direction = edge.directions[0];
    const angle = Math.atan2(end.y - start.y, end.x - start.x) * 180 / Math.PI + (direction.fromSystemId === edge.left ? 0 : 180);
    edge.arrow.setAttribute('transform', 'translate(' + ((start.x + end.x) / 2) + ' ' + ((start.y + end.y) / 2) +
      ') rotate(' + angle + ') scale(' + (1 / (camera?.scale || 1)) + ')');
  }

  function drawMap() {
    nodeElements = new Map();
    edgeElements = new Map();
    controls.nodes.replaceChildren();
    controls.edges.replaceChildren();
    if (!map) return;

    for (const link of map.connections) {
      const { fromSystemId: left, toSystemId: right } = link;
      if (!positions.has(left) || !positions.has(right) || left === right) continue;
      const key = edgeKey(left, right);
      let edge = edgeElements.get(key);
      if (!edge) {
        edge = { left, right, directions: [], line: svgElement('line', { class: 'galaxy-edge', 'vector-effect': 'non-scaling-stroke' }),
          arrow: svgElement('path', { d: 'M-3-4 3 0-3 4', class: 'galaxy-edge-direction', 'vector-effect': 'non-scaling-stroke' }) };
        edgeElements.set(key, edge);
      }
      edge.directions.push(link);
    }
    const edges = document.createDocumentFragment();
    for (const edge of edgeElements.values()) {
      edges.append(edge.line);
      const first = edge.directions[0];
      if (edge.directions.every(item => item.fromSystemId === first.fromSystemId)) edges.append(edge.arrow);
      positionEdge(edge);
    }
    controls.edges.append(edges);

    const nodes = document.createDocumentFragment();
    for (const system of map.systems) {
      const node = nodeArtwork(system);
      nodeElements.set(system.systemId, node);
      nodes.append(node.group);
      positionNode(system.systemId);
    }
    controls.nodes.append(nodes);
    drawMapState();
    renderCamera();
  }

  function renderCamera() {
    if (!camera || !root) return;
    const { x, y, scale } = camera;
    const oldScale = controls.svg.getAttribute('data-galaxy-scale');
    controls.world.setAttribute('transform', 'translate(' + (mapWidth / 2 - x * scale) + ' ' + (mapHeight / 2 - y * scale) + ') scale(' + scale + ')');
    if (oldScale !== String(scale)) {
      controls.svg.setAttribute('data-galaxy-scale', scale);
      for (const { art } of nodeElements.values()) art.setAttribute('transform', 'scale(' + (1 / scale) + ')');
      for (const edge of edgeElements.values()) positionEdge(edge);
    } else {
      for (const { art } of nodeElements.values()) {
        if (!art.hasAttribute('transform')) art.setAttribute('transform', 'scale(' + (1 / scale) + ')');
      }
    }
    controls.zoom.textContent = Math.round(scale * 100 / fitScale) + '%';
    controls.svg.classList.toggle('is-compact', positions.size > 55 && scale < fitScale * 1.8);
  }

  function queueCamera() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      renderCamera();
    });
  }

  function frameMap(ids = null) {
    const points = ids ? ids.map(id => positions.get(id)).filter(Boolean) : [...positions.values()];
    const extent = bounds(points);
    if (!extent || !mapWidth || !mapHeight) return;
    const scale = Math.min(
      Math.max(90, mapWidth - 130) / (extent.width || 150),
      Math.max(90, mapHeight - 125) / (extent.height || 150),
    );
    if (!ids) fitScale = scale;
    camera = { x: extent.x, y: extent.y, scale: clamp(scale, fitScale * 0.4, fitScale * 14) };
    renderCamera();
  }

  function resizeMap() {
    if (!root) return;
    const measured = controls.stage.getBoundingClientRect();
    const width = Math.round(measured.width);
    const height = Math.round(measured.height);
    if (!width || !height || (width === mapWidth && height === mapHeight)) return;
    mapWidth = width;
    mapHeight = height;
    controls.svg.setAttribute('viewBox', '0 0 ' + width + ' ' + height);
    if (camera) renderCamera();
    else frameMap();
  }

  function zoom(multiplier, point = null) {
    if (!camera) return;
    const scale = clamp(camera.scale * multiplier, fitScale * 0.36, fitScale * 16);
    const offsetX = point ? point.x - mapWidth / 2 : 0;
    const offsetY = point ? point.y - mapHeight / 2 : 0;
    camera.x += offsetX / camera.scale - offsetX / scale;
    camera.y += offsetY / camera.scale - offsetY / scale;
    camera.scale = scale;
    queueCamera();
  }

  function selectSystem(id, center = false) {
    if (!systemsById.has(id)) return;
    selectedId = id;
    setTab('system');
    drawSystemPanel();
    drawMapState();
    if (center && camera) {
      Object.assign(camera, positions.get(id));
      queueCamera();
    }
  }

  function changePoint(id, x, y) {
    positions.set(id, { systemId: id, x, y });
    positionNode(id);
    for (const edge of edgeElements.values()) {
      if (edge.left === id || edge.right === id) positionEdge(edge);
    }
  }

  async function commitPoint(previous) {
    const updated = positions.get(previous.systemId);
    if (!updated || (updated.x === previous.x && updated.y === previous.y)) return;
    try {
      const patch = layoutSaved ? [updated] : [...positions.values()];
      layoutSaved = true;
      updateGuide();
      const result = await saveSettings({ positions: patch });
      if (root && map) {
        map.mapSettings.positions = result.positions;
        feedback('Map position saved.');
      }
    } catch (error) {
      if (!root || !map) return;
      if (positions.get(previous.systemId) === updated) changePoint(previous.systemId, previous.x, previous.y);
      layoutSaved = Boolean(map.mapSettings.positions?.length);
      updateGuide();
      feedback(normaliseError(error), true);
    }
  }

  async function resetLayout() {
    const scope = map;
    const action = root.querySelector('[data-galaxy-action="reset-layout"]');
    action.disabled = true;
    try {
      const updated = await saveSettings({ resetPositions: true });
      if (!root || map !== scope) return;
      map.mapSettings.positions = updated.positions;
      layoutSaved = false;
      positions = mapPositions(map.systems, map.connections, []);
      drawMap();
      frameMap();
      updateGuide();
      feedback('Default map layout restored.');
    } catch (error) {
      feedback(normaliseError(error), true);
    } finally {
      action.disabled = false;
    }
  }

  function onPointerDown(event) {
    if (event.button !== 0 || !camera) return;
    const node = event.target.closest('[data-galaxy-node]');
    const move = node && moveMode;
    pointer = { id: event.pointerId, nodeId: node ? Number(node.dataset.galaxyNode) : null,
      point: move ? positions.get(Number(node.dataset.galaxyNode)) : { x: camera.x, y: camera.y },
      move, x: event.clientX, y: event.clientY, dragged: false };
  }

  function onPointerMove(event) {
    if (!pointer || event.pointerId !== pointer.id) return;
    const x = event.clientX - pointer.x;
    const y = event.clientY - pointer.y;
    if (!pointer.dragged && x * x + y * y < 25) return;
    if (!pointer.dragged) {
      controls.svg.setPointerCapture(pointer.id);
      controls.svg.classList.add('is-dragging');
      pointer.dragged = true;
    }
    if (pointer.move) {
      changePoint(pointer.nodeId, pointer.point.x + x / camera.scale, pointer.point.y + y / camera.scale);
    } else {
      camera.x = pointer.point.x - x / camera.scale;
      camera.y = pointer.point.y - y / camera.scale;
      queueCamera();
    }
  }

  function onPointerEnd(event) {
    if (!pointer || event.pointerId !== pointer.id) return;
    const previous = pointer;
    pointer = null;
    controls.svg.classList.remove('is-dragging');
    if (event.type === 'pointercancel') {
      if (previous.move && previous.dragged) changePoint(previous.nodeId, previous.point.x, previous.point.y);
      return;
    }
    if (previous.move && previous.dragged) void commitPoint(previous.point);
    if (!previous.dragged && previous.nodeId !== null) selectSystem(previous.nodeId);
  }


  async function populateEndpoint(side) {
    const select = root.querySelector('[data-galaxy-location="' + side + '"]');
    const endpoint = endpoints[side];
    const systemId = endpoint.system;
    select.disabled = true;
    select.innerHTML = options([], '', systemId === null ? 'Select a system first' : 'Loading known locations…');
    if (systemId === null) return;

    if (!detailCache.has(systemId)) {
      const details = request('system', { systemId }).then(endpointOptions);
      detailCache.set(systemId, details);
      details.catch(() => {
        if (detailCache.get(systemId) === details) detailCache.delete(systemId);
      });
    }
    let values;
    try {
      values = await detailCache.get(systemId);
    } catch {
      values = (bodiesBySystem.get(systemId) || []).filter(body => body.hasCoordinates)
        .map(body => ({ value: 'body:' + body.bodyId, label: body.name }));
    }
    if (!select.isConnected || endpoint.system !== systemId) return;
    if (!values.some(item => item.value === endpoint.location)) endpoint.location = '';
    select.innerHTML = options(values, endpoint.location, values.length ? 'No location specified' : 'No measured locations available');
    select.disabled = !values.length;
  }

  function populateRouteForm() {
    const values = (map?.systems || []).map(system => ({ value: system.systemId, label: system.name }))
      .sort((a, b) => a.label.localeCompare(b.label));
    for (const side of ['start', 'end']) {
      const endpoint = endpoints[side];
      if (!systemsById.has(endpoint.system)) Object.assign(endpoint, { system: null, location: '' });
      const select = root.querySelector('[data-galaxy-endpoint="' + side + '"]');
      select.innerHTML = options(values, endpoint.system, 'Select a system');
      select.disabled = !values.length;
      void populateEndpoint(side);
    }
    showRoute();
  }

  async function planRoute() {
    const start = endpoints.start;
    const end = endpoints.end;
    if (!start.system || !end.system || routeLoading) return;
    const attempt = ++routeId;
    route = null;
    routeError = '';
    routeLoading = true;
    drawMapState();
    showRoute();
    try {
      const result = await request('route', {
        startSystemId: start.system, endSystemId: end.system,
        startLocation: parseLocation(start.location), endLocation: parseLocation(end.location),
      });
      if (attempt !== routeId) return;
      route = result;
      if (root && result.systemIds?.length) frameMap(result.systemIds);
    } catch (error) {
      if (attempt === routeId) routeError = normaliseError(error);
    } finally {
      if (attempt === routeId) {
        routeLoading = false;
        if (root) {
          showRoute();
          drawMapState();
        }
      }
    }
  }

  async function updateOverlay(key, text, kind = 'custom') {
    const systemId = selectedId;
    const scope = mountVersion;
    if (!map || !systemsById.has(systemId)) return;
    const patch = key === 'marker' ? { marker: { systemId, label: text, kind } } : { annotation: { systemId, note: text } };
    try {
      const updated = await saveSettings(patch);
      if (!root || mountVersion !== scope) return;
      overlayRevision++;
      map.mapSettings.markers = updated.markers;
      map.mapSettings.annotations = updated.annotations;
      drawMapState();
      if (systemId === selectedId) {
        const otherEditor = key === 'marker' ? '[data-galaxy-annotation-form]' : '[data-galaxy-marker-form]';
        const otherForm = controls.system.querySelector(otherEditor);
        const draft = otherForm ? new FormData(otherForm) : [];
        drawSystemPanel();
        for (const [name, value] of draft) {
          const field = controls.system.querySelector(otherEditor)?.elements.namedItem(name);
          if (field) field.value = value;
        }
        controls.system.querySelector('[data-galaxy-annotations]').open = true;
        const affected = key === 'marker' ? 'label' : 'note';
        controls.system.querySelector('[name="' + affected + '"]').focus();
      }
      feedback((key === 'marker' ? 'Marker' : 'Annotation') + (text ? ' saved.' : ' removed.'));
    } catch (error) {
      if (root && mountVersion === scope) feedback(normaliseError(error), true);
    }
  }

  function setLayers() {
    const settings = { ...defaultLayers, ...map?.mapSettings?.layers };
    for (const checkbox of root.querySelectorAll('[data-galaxy-layer]')) {
      checkbox.checked = settings[checkbox.dataset.galaxyLayer];
      checkbox.disabled = !map?.systems.length;
    }
    const minerals = (map?.minerals || []).map(item => ({ value: item.materialId, label: item.name }));
    controls.mineral.innerHTML = options(minerals, selectedMineral, 'All known minerals');
    controls.mineral.disabled = !minerals.length;
    controls.mineralFilter.hidden = !settings.minerals;
  }

  async function changeLayer(checkbox) {
    const name = checkbox.dataset.galaxyLayer;
    const next = checkbox.checked;
    const scope = map;
    if (!scope || !Object.hasOwn(layers, name)) return;
    const previous = scope.mapSettings.layers[name];
    scope.mapSettings.layers[name] = next;
    setLayers();
    drawMapState();
    try {
      await saveSettings({ layers: { [name]: next } });
    } catch (error) {
      if (!root || map !== scope || scope.mapSettings.layers[name] !== next) return;
      scope.mapSettings.layers[name] = previous;
      setLayers();
      drawMapState();
      feedback(normaliseError(error), true);
    }
  }

  function onKey(event) {
    const focused = event.target;
    const resultButton = focused.closest('[data-galaxy-result]');
    if (focused === controls.search || resultButton) {
      const choices = [...controls.searchResults.querySelectorAll('button')];
      if (event.key === 'Escape') {
        controls.search.focus();
        controls.searchResults.hidden = true;
      } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        const offset = event.key === 'ArrowDown' ? 1 : -1;
        const index = resultButton ? choices.indexOf(resultButton) : -1;
        (choices[index + offset] || controls.search).focus();
      } else if (event.key === 'Enter' && focused === controls.search && !controls.searchResults.hidden) {
        event.preventDefault();
        choices[0]?.click();
      }
      return;
    }
    if (focused.getAttribute('role') === 'tab') {
      if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
        event.preventDefault();
        setTab(event.key === 'Home' ? 'system' : event.key === 'End' ? 'route' : panel === 'system' ? 'route' : 'system', true);
      }
      return;
    }
    if (!event.target.closest('.galaxy-svg') || !camera) return;
    const node = focused.closest('[data-galaxy-node]');
    const nodeId = node ? Number(node.dataset.galaxyNode) : null;
    if (node && ['Enter', ' '].includes(event.key)) {
      event.preventDefault();
      selectSystem(nodeId, true);
      return;
    }
    const moves = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    if (Object.hasOwn(moves, event.key)) {
      event.preventDefault();
      const [x, y] = moves[event.key];
      const step = (event.shiftKey ? 36 : 12) / camera.scale;
      if (node && moveMode) {
        const previous = positions.get(nodeId);
        changePoint(nodeId, previous.x + x * step, previous.y + y * step);
        void commitPoint(previous);
      } else if (node) {
        focusNextNode(nodeId, x, y);
      } else {
        camera.x += x * step;
        camera.y += y * step;
        queueCamera();
      }
    } else if (['+', '=', '-', 'Home'].includes(event.key)) {
      event.preventDefault();
      if (event.key === 'Home') frameMap();
      else zoom(event.key === '-' ? 0.8 : 1.25);
    }
  }

  function focusNextNode(id, x, y) {
    const origin = positions.get(id);
    let best = null;
    let lowestScore = Infinity;
    for (const point of positions.values()) {
      const dx = point.x - origin.x;
      const dy = point.y - origin.y;
      const ahead = dx * x + dy * y;
      if (ahead <= 0) continue;
      const across = dx * y - dy * x;
      const score = ahead + across ** 2 / ahead;
      if (score < lowestScore) {
        lowestScore = score;
        best = point;
      }
    }
    if (best) {
      selectSystem(best.systemId, true);
      nodeElements.get(best.systemId).group.focus();
    }
  }

  function onClick(event) {
    const result = event.target.closest('[data-galaxy-result]');
    if (result) {
      const systemId = Number(result.dataset.galaxyResult);
      const bodyId = result.dataset.galaxyBody;
      controls.search.value = '';
      controls.searchResults.hidden = true;
      selectSystem(systemId, true);
      if (bodyId) onOpenSystem(systemId, Number(bodyId));
      else nodeElements.get(systemId)?.group.focus();
      return;
    }
    const selection = event.target.closest('[data-galaxy-select]');
    if (selection) {
      selectSystem(Number(selection.dataset.galaxySelect), true);
      controls.system.querySelector('[data-galaxy-action="open-system"]')?.focus();
      return;
    }
    if (!event.target.closest('.galaxy-search')) controls.searchResults.hidden = true;
    const command = event.target.closest('[data-galaxy-action]')?.dataset.galaxyAction;
    switch (command) {
      case 'tab-system':
        setTab('system');
        break;
      case 'tab-route':
        setTab('route');
        break;
      case 'zoom-in':
        zoom(1.25);
        break;
      case 'zoom-out':
        zoom(0.8);
        break;
      case 'fit':
        frameMap();
        break;
      case 'edit-layout':
        moveMode = !moveMode;
        updateGuide();
        break;
      case 'reset-layout':
        void resetLayout();
        break;
      case 'open-system':
        if (selectedId !== null) onOpenSystem(selectedId);
        break;
      case 'start-here':
      case 'end-here': {
        const side = command === 'start-here' ? 'start' : 'end';
        Object.assign(endpoints[side], { system: selectedId, location: '' });
        endpointsChanged();
        populateRouteForm();
        setTab('route');
        root.querySelector('[data-galaxy-endpoint="' + side + '"]')?.focus();
        break;
      }
      case 'swap-route': {
        const oldStart = endpoints.start;
        endpoints.start = endpoints.end;
        endpoints.end = oldStart;
        endpointsChanged();
        populateRouteForm();
        break;
      }
      case 'clear-route':
        endpointsChanged();
        break;
      case 'remove-marker':
        void updateOverlay('marker', '');
        break;
      case 'remove-annotation':
        void updateOverlay('annotation', '');
        break;
    }
  }

  function onChange(event) {
    const control = event.target;
    if (control.dataset.galaxyLayer) {
      void changeLayer(control);
    } else if (control === controls.mineral) {
      selectedMineral = formValue(control.value);
      drawMapState();
    } else if (control.dataset.galaxyEndpoint) {
      const side = control.dataset.galaxyEndpoint;
      Object.assign(endpoints[side], { system: formValue(control.value), location: '' });
      endpointsChanged();
      void populateEndpoint(side);
    } else if (control.dataset.galaxyLocation) {
      endpoints[control.dataset.galaxyLocation].location = control.value;
      endpointsChanged();
    }
  }

  function onSubmit(event) {
    const form = event.target;
    if (!form.matches('[data-galaxy-route-form], [data-galaxy-marker-form], [data-galaxy-annotation-form]')) return;
    event.preventDefault();
    event.stopPropagation();
    if (form === controls.routeForm) void planRoute();
    else if (form.hasAttribute('data-galaxy-marker-form')) {
      const values = new FormData(form);
      void updateOverlay('marker', String(values.get('label')).trim(), String(values.get('kind')));
    }
    else void updateOverlay('annotation', String(new FormData(form).get('note')).trim());
  }


  function useMap(data) {
    map = {
      systems: data.systems || [],
      connections: data.connections || [],
      minerals: data.minerals || [],
      bodies: data.bodies || [],
      mapSettings: { positions: [], markers: [], annotations: [], ...data.mapSettings,
        layers: { ...defaultLayers, ...data.mapSettings?.layers } },
      needsSync: data.needsSync,
    };
    const saved = map.mapSettings.positions;
    layoutSaved = saved.length > 0;
    systemsById = new Map(map.systems.map(system => [system.systemId, system]));
    bodiesBySystem = new Map();
    for (const body of map.bodies) {
      if (!bodiesBySystem.has(body.systemId)) bodiesBySystem.set(body.systemId, []);
      bodiesBySystem.get(body.systemId).push(body);
    }
    positions = mapPositions(map.systems, map.connections, saved);
    if (!systemsById.has(selectedId)) selectedId = null;
    const connectionCount = new Set(map.connections.map(link => edgeKey(link.fromSystemId, link.toSystemId))).size;
    const systems = map.systems.length;
    controls.counts.textContent = count(systems) + (systems === 1 ? ' system' : ' systems') +
      ' · ' + count(connectionCount) + (connectionCount === 1 ? ' connection' : ' connections');
    controls.empty.textContent = map.needsSync ? 'Sync your Aurora save to populate the galaxy map.' : 'No discovered systems in this archive.';
    controls.empty.hidden = systems > 0;

    if (map.needsSync && systems) feedback('Sync your Aurora save to load the latest exploration data.');
    setLayers();
    drawMap();
    if (!camera) frameMap();
    drawSystemPanel();
    populateRouteForm();
    updateGuide();
    showSearch();
    if (focusOnMount !== null) {
      selectSystem(focusOnMount, true);
      focusOnMount = null;
    }
  }

  async function refresh() {
    const attempt = ++refreshId;
    try {
      await persist;
      if (attempt !== refreshId || !root) return;
      const observedOverlayRevision = overlayRevision;
      const data = await request('galaxy');
      if (attempt !== refreshId || !root) return;
      if (map && observedOverlayRevision !== overlayRevision) {
        data.mapSettings = { ...data.mapSettings, markers: map.mapSettings.markers, annotations: map.mapSettings.annotations };
      }
      if (lastRevision !== undefined && currentRevision !== lastRevision) {
        detailCache.clear();
        endpointsChanged();
      }
      lastRevision = currentRevision;
      useMap(data);

      if (layoutSaved) {
        const scope = map;
        const stored = new Set(scope.mapSettings.positions.map(point => point.systemId));
        const newPoints = [...positions.values()].filter(point => !stored.has(point.systemId));
        if (newPoints.length) {
          const updated = await saveSettings({ positions: newPoints });
          if (root && map === scope) scope.mapSettings.positions = updated.positions;
        }
      }
    } catch (error) {
      if (attempt !== refreshId || !root) return;
      const message = normaliseError(error);
      if (map) feedback(message, true);
      else {
        controls.empty.hidden = false;
        controls.empty.textContent = message;
        controls.counts.textContent = 'Galaxy map unavailable';
      }
    }
  }

  function mount(element, { revision, focusSystemId = null } = {}) {
    if (!element) return;
    if (root === element) {
      if (revision !== currentRevision) {
        currentRevision = revision;
        void refresh();
      }
      return;
    }
    unmount();
    mountVersion++;
    currentRevision = revision;
    focusOnMount = focusSystemId;
    root = element;
    root.innerHTML = layoutMarkup();
    const get = name => root.querySelector('[data-galaxy-' + name + ']');
    controls = {
      search: get('search'), searchResults: get('search-results'), stage: get('stage'),
      svg: root.querySelector('.galaxy-svg'), world: get('world'), edges: get('edges'), nodes: get('nodes'), empty: get('empty'),
      counts: get('counts'), zoom: get('zoom'), guide: get('guide'), feedback: get('feedback'),
      route: get('route'), routeForm: get('route-form'), routeResult: get('route-result'), system: get('system'),
      mineral: get('mineral'), mineralFilter: get('mineral-filter'),
    };
    root.addEventListener('click', onClick);
    root.addEventListener('keydown', onKey);
    root.addEventListener('change', onChange);
    root.addEventListener('submit', onSubmit);
    controls.search.addEventListener('input', showSearch);
    controls.search.addEventListener('focus', showSearch);
    controls.svg.addEventListener('pointerdown', onPointerDown);
    controls.svg.addEventListener('pointermove', onPointerMove);
    controls.svg.addEventListener('pointerup', onPointerEnd);
    controls.svg.addEventListener('pointercancel', onPointerEnd);
    controls.svg.addEventListener('pointerleave', event => {
      if (pointer && !controls.svg.hasPointerCapture(event.pointerId)) pointer = null;
    });
    controls.svg.addEventListener('click', event => {
      const node = event.target.closest('[data-galaxy-node]');
      if (node && event.detail === 0) selectSystem(Number(node.dataset.galaxyNode), true);
    });
    controls.svg.addEventListener('wheel', event => {
      if (!camera) return;
      event.preventDefault();
      const view = controls.svg.getBoundingClientRect();
      zoom(Math.exp(-clamp(event.deltaY * (event.deltaMode === 1 ? 16 : 1), -200, 200) / 450),
        { x: event.clientX - view.left, y: event.clientY - view.top });
    }, { passive: false });
    setTab(panel);
    if (map) useMap(map);
    else {
      drawSystemPanel();
      populateRouteForm();
      setLayers();
      updateGuide();
    }
    resize = new ResizeObserver(resizeMap);
    resize.observe(controls.stage);
    resizeMap();
    void refresh();
  }

  function unmount() {
    if (!root) return;
    root.removeEventListener('click', onClick);
    root.removeEventListener('keydown', onKey);
    root.removeEventListener('change', onChange);
    root.removeEventListener('submit', onSubmit);
    resize?.disconnect();
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
    root = null;
    pointer = null;
    controls = {};
    nodeElements.clear();
    edgeElements.clear();
    mapWidth = 0;
    mapHeight = 0;
    refreshId++;
  }

  return { mount, unmount };
}

