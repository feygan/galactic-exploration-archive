import { escapeText, icon } from './views.js';
import { stellarIconSlugs } from './celestial-stars.js';
import { starTypeName } from './stellar-types.js';
import { bodyAtlasPortrait, bodyIcon } from './body-icons.js';
import { nextSort, sortHeader, sortRows } from './table-sort.js';

const classes = new Map([[1, 'Planet'], [2, 'Moon'], [3, 'Asteroid'], [5, 'Comet']]);
const bodyGroups = [
  ['all', 'All bodies'],
  ['1', 'Planets'],
  ['2', 'Moons'],
  ['minor', 'Minor bodies'],
];
const celestialDirectory = '/assets/celestial/';
const maximumRows = 45;
const maximumDrawnPlanets = 14;
const maximumDrawnMoons = 14;
const dateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });
const numberFormat = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 4 });
const catalogueColumns = { name: 'Body', orbit: 'Orbits', surveyed: 'Geological survey' };
const mineralColumns = { name: 'Mineral', amount: 'Tonnes', accessibility: 'Accessibility' };
const mineralSortValues = {
  name: mineral => mineral.name,
  amount: mineral => mineral.amount,
  accessibility: mineral => mineral.accessibility,
};

function valueLabel(value, unit = '', fractionalDigits = 4) {
  if (!Number.isFinite(value)) return 'Unavailable';
  const formatter = fractionalDigits === 4 ? numberFormat : new Intl.NumberFormat('en-GB', { maximumFractionDigits: fractionalDigits });
  const formatted = value !== 0 && Math.abs(value) < Math.pow(10, -fractionalDigits) ? value.toExponential(2) : formatter.format(value);
  return unit ? formatted + ' ' + unit : formatted;
}

function dateLabel(value) {
  if (!value) return 'Unavailable';
  const day = String(value).match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  if (!day) return String(value);
  const date = new Date(day + 'T00:00:00Z');
  return Number.isNaN(date.getTime()) ? String(value) : dateFormat.format(date);
}

function countLabel(count, singular, plural = singular + 's') {
  return Number.isFinite(count) ? valueLabel(count) + ' ' + (count === 1 ? singular : plural) : 'Count unavailable';
}

function bodyClass(body) {
  return classes.get(body.bodyClass) ?? 'Body';
}

function surveyLabel(surveyed) {
  if (surveyed === true) return 'Surveyed';
  if (surveyed === false) return 'Unsurveyed';
  return 'Survey status unavailable';
}

function visibleStarName(star) {
  return star?.name || (star?.componentNumber ? 'Stellar component ' + star.componentNumber : 'Star');
}

function starArt(star) {
  const slug = String(star.spectralType ?? '').trim().toLowerCase().replace(/\s+/g, '');
  return `${celestialDirectory}star-${stellarIconSlugs.has(slug) ? slug : 'unknown'}.png`;
}

function celestialPortrait(art, className = '') {
  const classes = `class="system-celestial-icon ${className}"`;
  if (art.tile) return bodyAtlasPortrait(art, classes);
  return `<img ${classes} src="${art.url ?? art}" alt="">`;
}

function orbitPortrait(art, x, y, size) {
  const bounds = `class="system-orbit-art" x="${x - size / 2}" y="${y - size / 2}" width="${size}" height="${size}"`;
  if (art.tile) return bodyAtlasPortrait(art, bounds);
  return `<image ${bounds} href="${art.url ?? art}"/>`;
}

function orderBodies(left, right) {
  const leftMeasured = Number.isFinite(left.orbitalDistance) && left.orbitalDistance > 0;
  const rightMeasured = Number.isFinite(right.orbitalDistance) && right.orbitalDistance > 0;
  if (leftMeasured !== rightMeasured) return leftMeasured ? -1 : 1;
  if (leftMeasured && left.orbitalDistanceUnit === right.orbitalDistanceUnit && left.orbitalDistance !== right.orbitalDistance) {
    return left.orbitalDistance - right.orbitalDistance;
  }
  const rank = body => body.orbitNumber ?? body.planetNumber ?? Number.MAX_SAFE_INTEGER;
  return rank(left) - rank(right) || left.name.localeCompare(right.name);
}

function action(label, actionName, iconName, attributes = '', className = '') {
  return `<button type="button" class="button ${className}" data-system-action="${actionName}" ${attributes}>${iconName ? icon(iconName, 16) : ''}<span>${escapeText(label)}</span></button>`;
}

function notice(message, error = false) {
  return `<div class="notice ${error ? '' : 'notice-info'}" role="${error ? 'alert' : 'status'}">${icon(error ? 'alert' : 'info', 17)}<span>${escapeText(message)}</span></div>`;
}

function definition(term, description) {
  return `<div><dt>${escapeText(term)}</dt><dd>${escapeText(description)}</dd></div>`;
}

function getPlanetScene(planets, selectedBody) {
  if (planets.length <= maximumDrawnPlanets) return planets;
  const drawn = planets.slice(0, maximumDrawnPlanets);
  if (!selectedBody || !planets.includes(selectedBody) || drawn.includes(selectedBody)) return drawn;
  return [...drawn.slice(0, -1), selectedBody].sort(orderBodies);
}

function directMoons(model, bodyId) {
  return (model.children.get(bodyId) ?? []).filter(body => body.bodyClass === 2);
}

function moonScene(moons) {
  const radius = moon => Number.isFinite(moon.radiusKm) && moon.radiusKm > 0 ? moon.radiusKm : 0;
  return [...moons]
    .sort((left, right) => radius(right) - radius(left) || orderBodies(left, right) || left.bodyId - right.bodyId)
    .slice(0, maximumDrawnMoons)
    .sort(orderBodies);
}

function orbitMarkup(bodies, selectedBodyId, origin = 'orbit') {
  return bodies.map((body, index) => {
    const fraction = (index + 1) / (bodies.length + 1);
    const rx = 41 + fraction * 237;
    const ry = 24 + fraction * 94;
    const angles = [-22, 148, -149, 26, -7, 172, -162, 42, -38, 125, 8, -130, 64, -70];
    const angle = angles[index] * Math.PI / 180;
    const x = Math.round(307 + rx * Math.cos(angle));
    const y = Math.round(127 + ry * Math.sin(angle));
    const selected = body.bodyId === selectedBodyId;
    const name = escapeText(body.name);
    const art = body.art;
    const labelX = x > 307 ? x - 11 : x + 11;
    const labelAnchor = x > 307 ? 'end' : 'start';
    return {
      ring: `<ellipse class="system-orbit-ring ${selected ? 'system-orbit-ring-active' : ''}" cx="307" cy="127" rx="${rx.toFixed(1)}" ry="${ry.toFixed(1)}"/>`,
      node: `<g class="system-orbit-target ${selected ? 'system-orbit-target-active' : ''}" tabindex="0" role="button" aria-label="${name}" aria-pressed="${selected}" data-system-action="body" data-origin="${origin}" data-body-id="${escapeText(body.bodyId)}">
        <title>${name}</title>
        <circle class="system-orbit-hit" cx="${x}" cy="${y}" r="17"/>
        <circle class="system-orbit-halo" cx="${x}" cy="${y}" r="12"/>
        ${orbitPortrait(art, x, y, art.orbitSize)}
        <text x="${labelX}" y="${y - 11}" text-anchor="${labelAnchor}">${name}</text>
      </g>`,
    };
  });
}

function orbitDiagram(label, grid, marks, centre) {
  return `<svg class="system-orbit-svg" viewBox="0 0 614 254" role="group" aria-label="${escapeText(label)}">
    <defs>
      <pattern id="${grid}" x="0" y="0" width="23" height="23" patternUnits="userSpaceOnUse">
        <path d="M 23 0 L 0 0 0 23" fill="none" stroke="#244159" stroke-opacity=".52" stroke-width="1"/>
      </pattern>
    </defs>
    <rect width="614" height="254" fill="url(#${grid})"/>
    <path d="M29 127H585M307 13V241" class="system-orbit-axis"/>
    ${marks.map(item => item.ring).join('')}
    ${centre}
    ${marks.map(item => item.node).join('')}
  </svg>`;
}

function graphic(star, planets, selectedBody, showStarDetails) {
  const drawn = getPlanetScene(planets, selectedBody);
  const marks = orbitMarkup(drawn, selectedBody?.bodyId);
  const name = escapeText(visibleStarName(star));
  const centre = `<g class="system-orbit-target system-visual-star ${showStarDetails ? 'system-orbit-target-active' : ''}" tabindex="0" role="button"
      aria-label="${name}" aria-pressed="${showStarDetails}" data-system-action="star" data-origin="stellar-orbit" data-star-id="${escapeText(star.starId)}">
      <title>Open ${name} details</title>
      <circle class="system-orbit-hit" cx="307" cy="127" r="22"/>
      <circle class="system-orbit-halo" cx="307" cy="127" r="18"/>
      ${orbitPortrait(starArt(star), 307, 127, 42)}
      <text x="307" y="153" class="system-orbit-star-label" text-anchor="middle">${name}</text>
    </g>`;
  return orbitDiagram('Schematic planet orbits around ' + visibleStarName(star), 'system-orbit-grid', marks, centre);
}

function bodyOrbitGraphic(host, bodies, selection, origin) {
  const marks = orbitMarkup(bodies, selection?.bodyId, origin);
  const name = escapeText(host.name);
  const isMainChart = origin === 'moon-orbit';
  const selected = host.bodyId === selection?.bodyId;
  const portrait = orbitPortrait(host.art, 307, 127, 40);
  const centre = isMainChart
    ? `<g class="system-orbit-target ${selected ? 'system-orbit-target-active' : ''}" tabindex="0" role="button"
        aria-label="${name}" aria-pressed="${selected}" data-system-action="body" data-origin="moon-host" data-body-id="${escapeText(host.bodyId)}">
        <title>Open ${name} details</title>
        <circle class="system-orbit-hit" cx="307" cy="127" r="22"/>
        <circle class="system-orbit-halo" cx="307" cy="127" r="18"/>
        ${portrait}
        <text x="307" y="154" text-anchor="middle">${name}</text>
      </g>`
    : `${portrait}<text x="307" y="165" class="system-orbit-star-label" text-anchor="middle">${name}</text>`;
  const kind = isMainChart ? 'moon' : 'satellite';
  return orbitDiagram(`Schematic ${kind} orbits around ${host.name}`, `system-${kind}-grid`, marks, centre);
}

function satelliteGraphic(planet, satellites, selection) {
  const drawn = getPlanetScene(satellites, selection);
  const name = escapeText(planet.name);
  return `<details class="system-satellite-chart" ${selection?.parentBodyId === planet.bodyId ? 'open' : ''}>
    <summary>Satellite orbits around ${name} <span>${countLabel(satellites.length, 'body', 'bodies')}</span></summary>
    <div class="system-orbit-chart">${bodyOrbitGraphic(planet, drawn, selection, 'satellite')}</div>
    ${satellites.length > maximumDrawnPlanets ? `<p class="system-small">Showing ${maximumDrawnPlanets} of ${valueLabel(satellites.length)} satellite orbits.</p>` : ''}
  </details>`;
}

function moonOrbitView(host, model, view) {
  const moons = directMoons(model, host.bodyId);
  const drawn = moonScene(moons);
  const selected = model.byBody.get(view.bodyId);
  return `<section class="widget system-orbits" aria-labelledby="system-orbits-title">
    <div class="system-orbit-heading">
      <div class="widget-header">${icon('moon', 18)}<h2 id="system-orbits-title" tabindex="-1">${escapeText(host.name)} moon orbits</h2></div>
      ${action('Back to stellar orbits', 'stellar-orbits', 'back', '', 'button-text')}
    </div>
    <div class="system-orbit-chart">${bodyOrbitGraphic(host, drawn, selected, 'moon-orbit')}</div>
    <div class="system-orbit-caption"><span>Orbital order is schematic. Colours, sizes, angles and spacing are illustrative.</span><span>${countLabel(moons.length, 'known moon')}</span></div>
    ${moons.length > drawn.length ? `<p class="system-small">Showing ${drawn.length} of ${valueLabel(moons.length)} known moons, prioritised by recorded radius. All known moons are in the body catalogue.</p>` : ''}
  </section>`;
}

function orbitView(model, view) {
  const moonHost = model.byBody.get(view.moonHostId);
  if (moonHost) return moonOrbitView(moonHost, model, view);
  const selected = model.stars.get(view.starId);
  const planets = selected ? model.bodies.filter(body => body.bodyClass === 1 && body.starId === selected.starId).sort(orderBodies) : [];
  const orbitSelection = model.byBody.get(view.bodyId);
  const selectedPlanet = orbitSelection?.bodyClass === 1 ? orbitSelection : model.byBody.get(orbitSelection?.parentBodyId);
  const satellites = selectedPlanet?.starId === selected?.starId ? model.children.get(selectedPlanet?.bodyId) ?? [] : [];
  return `<section class="widget system-orbits" aria-labelledby="system-orbits-title">
    <div class="widget-header">${icon('system', 18)}<h2 id="system-orbits-title">Stellar orbits</h2></div>
    ${model.stars.size ? `<ul class="system-stars" aria-label="Stellar components">${[...model.stars.values()].map(star => {
      const parent = model.stars.get(star.parentStarId) ?? model.starsByComponent.get(star.orbitingComponent);
      const descriptors = [star.spectralType, parent && 'orbits ' + visibleStarName(parent)].filter(Boolean).join(' · ');
      return `<li><button type="button" class="system-star-switch" data-system-action="star" data-origin="stellar-tab" data-star-id="${escapeText(star.starId)}" aria-pressed="${star.starId === view.starId}">
        ${celestialPortrait(starArt(star))}
        <span class="system-star-switch-name"><span>${escapeText(visibleStarName(star))}</span>${descriptors ? `<small>${escapeText(descriptors)}</small>` : ''}</span>
      </button></li>`;
    }).join('')}</ul>` : ''}
    ${selected ? `<div class="system-orbit-chart">${graphic(selected, planets, selectedPlanet, view.showStarDetails)}</div>
      <div class="system-orbit-caption"><span>Orbital order is schematic. Colours, sizes, angles and spacing are illustrative.</span>${Number.isFinite(selected.luminositySolar) ? `<span>Stellar luminosity · ${escapeText(valueLabel(selected.luminositySolar, 'L☉'))}</span>` : ''}</div>
      ${planets.length > maximumDrawnPlanets ? `<p class="system-small">Showing ${maximumDrawnPlanets} planetary orbits, including the selected planet where applicable. All known bodies are in the catalogue.</p>` : ''}
      ${!planets.length ? '<p class="system-small">No known planets orbit this stellar component.</p>' : ''}
      ${satellites.length ? satelliteGraphic(selectedPlanet, satellites, orbitSelection) : ''}
    ` : '<p class="system-small">Stellar component data is unavailable for this system.</p>'}
  </section>`;
}

function matchesBody(body, model, view) {
  if (view.group === 'minor' && (body.bodyClass === 1 || body.bodyClass === 2)) return false;
  if (view.group !== 'all' && view.group !== 'minor' && String(body.bodyClass) !== view.group) return false;
  if (view.hostFilter && body.starId !== view.hostFilter) return false;
  const needle = view.query.trim().toLowerCase();
  if (!needle) return true;
  return [body.name, body.bodyType, bodyClass(body), model.byBody.get(body.parentBodyId)?.name, visibleStarName(model.stars.get(body.starId))].some(value => String(value ?? '').toLowerCase().includes(needle));
}

function orbitName(body, model) {
  const parent = model.byBody.get(body.parentBodyId);
  const host = model.stars.get(body.starId);
  return parent?.name || (host ? visibleStarName(host) : null);
}

function catalogueResults(model, view) {
  const filtered = model.bodies.filter(body => matchesBody(body, model, view));
  const pageCount = Math.max(1, Math.ceil(filtered.length / maximumRows));
  const page = Math.max(0, Math.min(view.bodyPage, pageCount - 1));
  if (!filtered.length) return '<p class="system-small system-no-results" role="status">No known bodies match these filters.</p>';
  const start = page * maximumRows;
  const ordered = sortRows(filtered, view.catalogueSort, {
    name: body => body.name,
    orbit: body => orbitName(body, model),
    surveyed: body => typeof body.surveyed === 'boolean' ? surveyLabel(body.surveyed) : null,
  });
  const visible = ordered.slice(start, start + maximumRows);
  return `<div class="system-table-scroll"><table class="system-table">
    <thead><tr>${Object.entries(catalogueColumns).map(([key, label]) =>
      sortHeader(label, key, view.catalogueSort, { scope: 'catalogue' })).join('')}</tr></thead>
    <tbody>${visible.map(body => `<tr class="${view.bodyId === body.bodyId ? 'system-row-active' : ''}">
        <td><button class="system-body-button" type="button" aria-pressed="${view.bodyId === body.bodyId}" data-system-action="body" data-origin="catalogue" data-body-id="${escapeText(body.bodyId)}">${celestialPortrait(body.art)}
          <span><strong>${escapeText(body.name)}</strong><small>${escapeText(body.bodyType || bodyClass(body))}</small></span></button></td>
        <td>${escapeText(orbitName(body, model) || 'Unavailable')}</td>
        <td><span class="system-survey-status ${body.surveyed ? 'system-survey-done' : ''}">${surveyLabel(body.surveyed)}</span></td>
      </tr>`).join('')}</tbody>
  </table></div>
  <div class="system-pagination">
    <span role="status">${valueLabel(start + 1)}–${valueLabel(start + visible.length)} of ${countLabel(filtered.length, 'body', 'bodies')}</span>
    ${pageCount > 1 ? `<div>
      ${action('Previous', 'page-prev', 'back', page === 0 ? 'disabled' : '')}
      ${action('Next', 'page-next', 'arrow', page >= pageCount - 1 ? 'disabled' : '')}
    </div>` : ''}
  </div>`;
}

function catalogue(model, view) {
  return `<section class="widget system-catalogue" aria-labelledby="system-catalogue-title">
    <div class="widget-header">${icon('planet', 18)}<h2 id="system-catalogue-title">Body catalogue</h2></div>
    <div class="system-filters">
      <label class="form-field"><span>Find a body</span><input type="search" data-system-field="body-search" placeholder="Name or type" value="${escapeText(view.query)}" autocomplete="off"></label>
      <label class="form-field"><span>Body type</span><select data-system-field="body-group">${bodyGroups.map(([key, label]) => `<option value="${key}" ${view.group === key ? 'selected' : ''}>${label}</option>`).join('')}</select></label>
      ${model.stars.size > 1 ? `<label class="form-field"><span>Host star</span><select data-system-field="body-host"><option value="">All stars</option>${[...model.stars.values()].map(star => `<option value="${escapeText(star.starId)}" ${view.hostFilter === star.starId ? 'selected' : ''}>${escapeText(visibleStarName(star))}</option>`).join('')}</select></label>` : ''}
    </div>
    <div data-system-region="catalogue">${catalogueResults(model, view)}</div>
  </section>`;
}

function mineralSummary(body, sort) {
  if (body.surveyed === false) return '<p class="system-small">Mineral results become available after this civilisation surveys the body.</p>';
  if (!Array.isArray(body.minerals)) return '<p class="system-small">Mineral information is unavailable for this body.</p>';
  if (!body.minerals.length) return '<p class="system-small">No known mineral deposits.</p>';
  return `<table class="system-table system-minerals">
    <thead><tr>${Object.entries(mineralColumns).map(([key, label]) =>
      sortHeader(label, key, sort, { scope: 'minerals' })).join('')}</tr></thead>
    <tbody>${sortRows(body.minerals, sort, mineralSortValues).map(mineral => `<tr><td>${escapeText(mineral.name || 'Unnamed mineral')}</td><td>${escapeText(valueLabel(mineral.amount))}</td><td>${escapeText(valueLabel(mineral.accessibility))}</td></tr>`).join('')}</tbody>
  </table>`;
}

function colonyList(colonies, canOpen = false) {
  return `<ul class="system-compact-list">${colonies.map(colony => {
    const open = canOpen && Number.isSafeInteger(colony.colonyId);
    const name = open ? action(colony.name, 'colony', 'colonies', `data-colony-id="${colony.colonyId}"`, 'button-text system-colony-button') : `<span>${escapeText(colony.name)}</span>`;
    const population = colony.populationMillions ?? colony.population;
    return `<li>${name}<span>${escapeText(Number.isFinite(population) ? valueLabel(population, 'million') : 'Population unavailable')}</span></li>`;
  }).join('')}</ul>`;
}

function noteForm(scope, name, text, savedText = text) {
  const subject = 'Personal notes for ' + name;
  return `<form data-system-form="save-note" data-note-scope="${scope}">
    <label class="form-field"><span>${escapeText(subject)}</span><textarea name="note" rows="3" maxlength="4000" placeholder="Add a note">${escapeText(text)}</textarea></label>
    <div class="system-note-actions">
      <button type="submit" class="button">${icon('check', 16)} Save note</button>
      <button type="button" class="button button-text" data-system-action="delete-note" ${savedText ? '' : 'hidden'}>${icon('close', 16)} Delete note</button>
      <span data-system-region="note-status" role="status"></span>
    </div>
  </form>`;
}

function openStar(star, label) {
  return openOrbitTarget(label, 'star', star.starId, starArt(star));
}

function openOrbitTarget(label, kind, id, art) {
  return `<button type="button" class="button button-text" data-origin="detail" data-system-action="${kind}" data-${kind}-id="${escapeText(id)}">
    ${celestialPortrait(art)}<span>${escapeText(label)}</span></button>`;
}

function starDetails(star, model, view) {
  const name = visibleStarName(star);
  const parent = model.stars.get(star.parentStarId) ?? model.starsByComponent.get(star.orbitingComponent);
  const companionStars = [...model.stars.values()].filter(candidate => candidate.starId !== star.starId &&
    (candidate.parentStarId === star.starId || model.starsByComponent.get(candidate.orbitingComponent)?.starId === star.starId));
  const orbitingBodies = model.bodies.filter(body => body.starId === star.starId && !model.byBody.has(body.parentBodyId));
  const directlyOrbitingPlanets = orbitingBodies.filter(body => body.bodyClass === 1);
  return `<div class="system-body-hero">
      ${celestialPortrait(starArt(star), 'system-celestial-hero')}
      <div><span class="system-eyebrow">${escapeText(starTypeName(star.spectralType))}</span><h2 id="system-detail-title">${escapeText(name)}</h2></div>
    </div>
    ${view.canOpenStellarReport || view.canOpenArtwork ? `<div class="system-detail-actions">
      ${view.canOpenStellarReport ? action('Open star report', 'star-report', 'reports', '', 'button-primary') : ''}
      ${view.canOpenArtwork ? action('Star artwork', 'star-artwork', 'stars') : ''}
    </div>` : ''}
    <dl class="system-facts">
      ${definition('Spectral type', star.spectralType || 'Unavailable')}
      ${definition('Effective temperature', valueLabel(star.effectiveTemperatureK, 'K', 0))}
      ${definition('Mass (Sun = 1)', valueLabel(star.massSolar))}
      ${definition('Radius (Sun = 1)', valueLabel(star.radiusSolar))}
      ${definition('Luminosity (Sun = 1)', valueLabel(star.luminositySolar))}
      ${definition('Orbits', parent ? visibleStarName(parent) : star.orbitingComponent ? 'Parent star unavailable' : 'No parent star recorded')}
      ${parent && Number.isFinite(star.eccentricity) ? definition('Orbital eccentricity', valueLabel(star.eccentricity)) : ''}
      ${parent && star.orbitalDistanceUnit ? definition('Orbital distance', valueLabel(star.orbitalDistance, star.orbitalDistanceUnit)) : ''}
      ${parent && star.orbitalPeriodUnit ? definition('Orbital period', valueLabel(star.orbitalPeriod, star.orbitalPeriodUnit)) : ''}
    </dl>
    ${!Object.hasOwn(star, 'massSolar') ? '<p class="system-small system-stellar-sync">Sync the Aurora save to load the available stellar measurements.</p>' : ''}
    ${parent ? openStar(parent, 'Open ' + visibleStarName(parent)) : ''}
    ${companionStars.length ? `<section class="system-detail-section"><h3>Orbiting stars</h3>
      <ul class="system-satellite-list">${companionStars.map(companion => `<li>${openStar(companion, visibleStarName(companion))}</li>`).join('')}</ul>
    </section>` : ''}
    <section class="system-detail-section"><h3>Orbiting bodies</h3>
      ${directlyOrbitingPlanets.length ? `<ul class="system-satellite-list">${directlyOrbitingPlanets.map(body => `<li>
        ${openOrbitTarget(body.name, 'body', body.bodyId, body.art)}
      </li>`).join('')}</ul>` : `<p class="system-small">${orbitingBodies.length ? 'No directly orbiting planets are listed.' : 'No directly orbiting bodies are recorded.'}</p>`}
      ${orbitingBodies.length ? action('Browse bodies for ' + name, 'browse-star-bodies', 'planet', `data-star-id="${escapeText(star.starId)}"`, 'button-text') : ''}
    </section>`;
}

function detail(model, view) {
  const selectedStar = view.showStarDetails ? model.stars.get(view.starId) : null;
  if (selectedStar) return starDetails(selectedStar, model, view);
  const body = model.byBody.get(view.bodyId);
  if (!body) return `<div class="system-detail-empty">${icon('planet', 30)}<h2 id="system-detail-title">System details</h2><p>Choose a star or body from the orbit diagram or catalogue.</p></div>`;
  const star = model.stars.get(body.starId);
  const parent = model.byBody.get(body.parentBodyId);
  const satellites = model.children.get(body.bodyId) ?? [];
  const showMoonButton = view.moonHostId !== body.bodyId && satellites.some(item => item.bodyClass === 2);
  const colonies = model.colonies.filter(colony => colony.bodyId === body.bodyId);
  return `<div class="system-body-hero">${celestialPortrait(body.art, 'system-celestial-hero')}
    <div><span class="system-eyebrow">${escapeText(body.bodyType || bodyClass(body))}</span><h2 id="system-detail-title">${escapeText(body.name)}</h2><span class="system-survey-status ${body.surveyed ? 'system-survey-done' : ''}">${surveyLabel(body.surveyed)}</span></div></div>
    ${view.canOpenDossier || view.canOpenTerraforming || showMoonButton ? `<div class="system-detail-actions">
      ${view.canOpenDossier ? action('Open dossier', 'dossier', 'reports', `data-body-id="${escapeText(body.bodyId)}"`, 'button-primary') : ''}
      ${view.canOpenTerraforming ? action('Plan terraforming', 'terraforming', 'terraforming', `data-body-id="${escapeText(body.bodyId)}"`) : ''}
      ${showMoonButton ? action('Moon orbits', 'moon-orbits', 'moon', `data-origin="moon-orbits-button" data-body-id="${escapeText(body.bodyId)}"`) : ''}
    </div>` : ''}
    <dl class="system-facts">
      ${definition('Host star', star ? visibleStarName(star) : 'Unavailable')}
      ${definition('Orbits', parent?.name || (star ? visibleStarName(star) : 'Unavailable'))}
      ${definition('Orbital distance', body.orbitalDistanceUnit ? valueLabel(body.orbitalDistance, body.orbitalDistanceUnit) : 'Unavailable')}
      ${definition('Orbital period', valueLabel(body.orbitalPeriodHours, 'h'))}
      ${definition('Radius', valueLabel(body.radiusKm, 'km'))}
      ${definition('Surface gravity', valueLabel(body.gravityEarth, 'g'))}
      ${definition('Surface temperature', valueLabel(body.surfaceTemperatureC, '°C'))}
      ${definition('Atmospheric pressure', valueLabel(body.atmospherePressureAtm, 'atm'))}
      ${definition('Hydrosphere', Number.isFinite(body.hydrospherePercent) ? valueLabel(body.hydrospherePercent) + '%' : 'Unavailable')}
      ${definition('Dominant terrain', body.dominantTerrain || 'Unavailable')}
      ${body.art.rings ? definition('Ring system', body.art.rings) : ''}
    </dl>
    <details class="system-orbit-facts">
      <summary>More orbital and physical data</summary>
      <dl class="system-facts">
        ${definition('Eccentricity', valueLabel(body.eccentricity))}
        ${definition('Rotation period', valueLabel(body.rotationHours, 'h'))}
        ${definition('Mass (Earth = 1)', valueLabel(body.massEarth))}
        ${definition('Density (Earth = 1)', valueLabel(body.densityEarth))}
        ${definition('Tidally locked', body.tidallyLocked === true ? 'Yes' : body.tidallyLocked === false ? 'No' : 'Unavailable')}
      </dl>
    </details>
    ${parent ? action('Open ' + parent.name, 'body', 'back', `data-origin="detail" data-body-id="${escapeText(parent.bodyId)}"`, 'button-text') : ''}
    ${star ? openStar(star, 'Open ' + visibleStarName(star)) : ''}
    ${satellites.length ? `<section class="system-detail-section"><h3>Satellites</h3>
      <ul class="system-satellite-list">${satellites.map(item => `<li>${openOrbitTarget(item.name, 'body', item.bodyId, item.art)}</li>`).join('')}</ul>
    </section>` : ''}
    <section class="system-detail-section"><h3>Known minerals</h3><div data-system-region="minerals">${mineralSummary(body, view.mineralSort)}</div></section>
    ${colonies.length ? `<section class="system-detail-section"><h3>Own colonies</h3>${colonyList(colonies, view.canOpenColony)}</section>` : ''}
    <section class="system-detail-section">${noteForm('body', body.name, view.bodyNoteDrafts.get(body.bodyId) ?? body.note ?? '', body.note ?? '')}</section>`;
}

function jumpList(model) {
  const local = new Map(model.jumpPoints.map(point => [point.jumpPointId, point]));
  const outgoing = new Set(model.connections.map(edge => edge.fromJumpPointId));
  const unlinked = model.jumpPoints.filter(point => !outgoing.has(point.jumpPointId));
  if (!model.connections.length && !unlinked.length) return '<p class="system-small">No jump points are available for this system.</p>';
  return `<ul class="system-link-list">
    ${model.connections.map(edge => {
      const jump = local.get(edge.fromJumpPointId);
      const range = localRange(jump);
      return `<li><button type="button" class="system-jump-link" data-system-action="open" data-system-id="${escapeText(edge.toSystemId)}">
        <span class="system-jump-icon">${icon('connection', 18)}</span>
        <span><strong>${escapeText(edge.toName)}</strong><small>Explored connection${range ? ' · ' + escapeText(range) + ' from system origin' : ''}</small></span>
        ${icon('arrow', 16)}
      </button></li>`;
    }).join('')}
    ${unlinked.map((point, index) => {
      const range = localRange(point);
      const label = point.explored ? 'Known jump point' : point.charted ? 'Charted local point' : 'Recorded arrival point';
      const status = point.explored ? 'Destination unavailable' : point.charted ? 'Unexplored' : 'Outbound connection unavailable';
      return `<li class="system-jump-unknown"><span class="system-jump-icon">${icon('system', 18)}</span>
        <span><strong>${label} ${index + 1}</strong><small>${status}${range ? ' · ' + escapeText(range) + ' from system origin' : ''}</small></span>
      </li>`;
    }).join('')}
  </ul>`;
}

function localRange(point) {
  if (!Number.isFinite(point?.xKm) || !Number.isFinite(point?.yKm)) return '';
  return valueLabel(Math.hypot(point.xKm, point.yKm), 'km', 0);
}

function systemExtras(model, view) {
  const system = model.system;
  return `<div class="system-secondary">
    <section class="widget" aria-labelledby="system-jumps-title"><div class="widget-header">${icon('connection', 18)}<h2 id="system-jumps-title">Jump points</h2></div>${jumpList(model)}</section>
    <section class="widget" aria-labelledby="system-colonies-title"><div class="widget-header">${icon('colonies', 18)}<h2 id="system-colonies-title">Own colonies</h2></div>
      ${model.colonies.length ? colonyList(model.colonies, view.canOpenColony) : '<p class="system-small">No own colonies shown in this system.</p>'}
    </section>
    <section class="widget system-notes" aria-labelledby="system-notes-title"><div class="widget-header">${icon('reports', 18)}<h2 id="system-notes-title">System notes</h2></div>
      ${noteForm('system', system.name, view.note)}
      <p class="system-small">Shown on the Galaxy Map when the annotations layer is enabled.</p>
    </section>
  </div>`;
}

function activeSystem(model, systems, view, allowBack) {
  const system = model.system;
  const coverage = system.gravitationalSurveyComplete;
  return `<div class="system-topline">
    <div class="system-topline-actions">
      ${allowBack ? action('Galaxy Map', 'map', 'back', '', 'button-text') : ''}
      ${view.canOpenStellarReport ? action('System report', 'system-report', 'reports', '', 'button-text') : ''}
      ${view.canOpenArtwork ? action('System artwork', 'artwork', 'stars', '', 'button-text') : ''}
    </div>
    <label class="form-field system-picker"><span>Known system</span>${systemSelector(systems, system.systemId)}</label>
  </div>
  <header class="system-hero">
    <div>
      <span class="system-eyebrow">Discovered ${escapeText(dateLabel(system.gameDate))}</span>
      <h2 tabindex="-1" data-system-region="heading">${escapeText(system.name)}</h2>
      <p>${escapeText(countLabel(model.stars.size, 'star'))} <span aria-hidden="true">·</span> ${escapeText(countLabel(system.knownPlanets, 'planet'))} <span aria-hidden="true">·</span> ${escapeText(countLabel(system.knownMoons, 'moon'))}</p>
    </div>
    <dl class="system-hero-facts">
      ${definition('Geological surveys', Number.isFinite(system.surveyedBodies) && Number.isFinite(system.totalBodies) ? valueLabel(system.surveyedBodies) + ' of ' + valueLabel(system.totalBodies) + ' bodies' : 'Unavailable')}
      ${definition('Gravitational survey', coverage === true ? 'Complete' : coverage === false ? 'Incomplete' : 'Unavailable')}
    </dl>
  </header>
  <div class="system-layout">
    <div class="system-primary"><div data-system-region="orbits">${orbitView(model, view)}</div>${catalogue(model, view)}</div>
    <section class="widget system-detail" aria-labelledby="system-detail-title" data-system-region="detail" aria-live="polite" tabindex="-1">${detail(model, view)}</section>
  </div>
  ${systemExtras(model, view)}`;
}

function systemSelector(systems, systemId) {
  return `<select data-system-field="select-system" aria-label="Known system"><option value="">Choose a system</option>${systems.map(item => `<option value="${escapeText(item.systemId)}" ${item.systemId === systemId ? 'selected' : ''}>${escapeText(item.name)}</option>`).join('')}</select>`;
}

function pickSystem(systems, allowBack, needsSync) {
  if (needsSync || !systems.length) {
    return notice(needsSync ? 'Sync the Aurora save to populate the System Explorer.' : 'No discovered star systems are available.');
  }
  return `<section class="widget system-picker-card"><div class="widget-header">${icon('system', 22)}<h2>Choose a star system</h2></div>
    <label class="form-field"><span>Discovered systems</span>${systemSelector(systems, null)}</label>
    ${allowBack ? action('Galaxy Map', 'map', 'back', '', 'button-text') : ''}
  </section>`;
}

function dataModel(data) {
  const stars = new Map((data.stars ?? [])
    .filter(star => star.systemId === data.system.systemId && Number.isSafeInteger(star.starId))
    .map(star => [star.starId, star]));
  const starsByComponent = new Map();
  const duplicateComponents = new Set();
  for (const star of stars.values()) {
    if (!Number.isSafeInteger(star.componentNumber)) continue;
    if (starsByComponent.has(star.componentNumber)) duplicateComponents.add(star.componentNumber);
    else starsByComponent.set(star.componentNumber, star);
  }
  for (const component of duplicateComponents) starsByComponent.delete(component);
  const isSol = data.system.isSol ?? (data.system.name.trim().toLowerCase() === 'sol');
  const bodies = (data.bodies ?? []).map(body => ({ ...body, art: bodyIcon(body, stars.get(body.starId), isSol) }))
    .sort((left, right) => left.bodyClass - right.bodyClass || orderBodies(left, right));
  const byBody = new Map(bodies.map(body => [body.bodyId, body]));
  const children = new Map();
  for (const body of bodies) {
    if (!byBody.has(body.parentBodyId) || body.parentBodyId === body.bodyId) continue;
    const siblings = children.get(body.parentBodyId) ?? [];
    siblings.push(body);
    children.set(body.parentBodyId, siblings);
  }
  return {
    system: data.system,
    stars,
    starsByComponent,
    bodies,
    byBody,
    children,
    jumpPoints: data.jumpPoints ?? [],
    connections: data.connections ?? [],
    colonies: data.colonyDirectory ?? data.colonies ?? [],
  };
}

export function createSystemView({
  request, onOpenSystem, onBack, onOpenDossier, onOpenArtwork, onOpenStellarReport, onOpenColony, onOpenTerraforming,
}) {
  let container;
  let listeners;
  let model;
  let sequence = 0;
  const view = {
    starId: null,
    bodyId: null,
    moonHostId: null,
    showStarDetails: false,
    canOpenDossier: typeof onOpenDossier === 'function',
    canOpenTerraforming: typeof onOpenTerraforming === 'function',
    canOpenArtwork: typeof onOpenArtwork === 'function',
    canOpenStellarReport: typeof onOpenStellarReport === 'function',
    canOpenColony: typeof onOpenColony === 'function',
    query: '',
    group: 'all',
    hostFilter: null,
    bodyPage: 0,
    catalogueSort: null,
    mineralSort: null,
    note: '',
    bodyNoteDrafts: new Map(),
    savingNotes: new Set(),
  };

  function destroy() {
    sequence += 1;
    listeners?.abort();
    listeners = null;
    container = null;
    model = null;
  }

  function region(name) {
    return container?.querySelector('[data-system-region="' + name + '"]');
  }

  function refreshCatalogue(preserveScroll = false) {
    const panel = region('catalogue');
    if (!panel || !model) return;
    const scroll = preserveScroll ? panel.querySelector('.system-table-scroll')?.scrollTop ?? 0 : 0;
    panel.innerHTML = catalogueResults(model, view);
    if (scroll) panel.querySelector('.system-table-scroll')?.scrollTo({ top: scroll });
  }

  function openConnection(systemId) {
    if (!Number.isSafeInteger(systemId)) return;
    if (onOpenSystem) onOpenSystem(systemId);
    else mount(container, { systemId });
  }

  function refreshSelection() {
    region('orbits').innerHTML = orbitView(model, view);
    region('detail').innerHTML = detail(model, view);
    refreshCatalogue(true);
  }

  function selectBody(id, origin) {
    const body = model.byBody.get(id);
    if (!body) return;
    const inMoonView = id === view.moonHostId || (body.bodyClass === 2 && body.parentBodyId === view.moonHostId);
    if (!inMoonView) view.moonHostId = null;
    view.bodyId = id;
    view.showStarDetails = false;
    if (model.stars.has(body.starId)) view.starId = body.starId;
    refreshSelection();
    const control = [...container.querySelectorAll('[data-body-id]')].find(element => Number(element.dataset.bodyId) === id && element.dataset.origin === origin);
    if (origin === 'detail') region('detail').focus({ preventScroll: true });
    else control?.focus({ preventScroll: true });
    if (container.clientWidth < 806) region('detail').scrollIntoView({ block: 'nearest' });
  }

  function changeStar(id, origin) {
    if (!model.stars.has(id)) return;
    view.starId = id;
    view.bodyId = null;
    view.moonHostId = null;
    view.showStarDetails = true;
    refreshSelection();
    const control = [...region('orbits').querySelectorAll('[data-star-id]')]
      .find(element => Number(element.dataset.starId) === id && element.dataset.origin === origin);
    if (origin === 'detail') region('detail').focus({ preventScroll: true });
    else control?.focus({ preventScroll: true });
    if (container.clientWidth < 806) region('detail').scrollIntoView({ block: 'nearest' });
  }

  function openMoonOrbits(id) {
    if (id !== view.bodyId || !directMoons(model, id).length) return;
    view.moonHostId = id;
    refreshSelection();
    const orbits = region('orbits');
    orbits.querySelector('#system-orbits-title')?.focus({ preventScroll: true });
    orbits.scrollIntoView({ block: 'nearest' });
  }

  function returnToStellarOrbits() {
    const hostId = view.moonHostId;
    view.moonHostId = null;
    selectBody(hostId, 'moon-orbits-button');
  }

  function browseStarBodies(id) {
    if (!model.stars.has(id)) return;
    view.hostFilter = id;
    view.group = 'all';
    view.query = '';
    view.bodyPage = 0;
    const searchField = container.querySelector('[data-system-field="body-search"]');
    const groupField = container.querySelector('[data-system-field="body-group"]');
    const hostField = container.querySelector('[data-system-field="body-host"]');
    searchField.value = '';
    groupField.value = 'all';
    if (hostField) hostField.value = String(id);
    refreshCatalogue();
    searchField.focus();
  }

  function activate(target) {
    const sortControl = target.closest('[data-table-sort]');
    if (sortControl) {
      sortTable(sortControl);
      return;
    }
    const control = target.closest('[data-system-action]');
    if (!control || control.disabled) return;
    switch (control.dataset.systemAction) {
      case 'map':
        onBack?.();
        break;
      case 'artwork':
        if (model) onOpenArtwork?.('system', model.system.systemId);
        break;
      case 'star-artwork':
        if (model && view.showStarDetails && model.stars.has(view.starId)) {
          onOpenArtwork?.('star', view.starId);
        }
        break;
      case 'system-report':
        if (model) onOpenStellarReport?.(model.system.systemId, null);
        break;
      case 'star-report':
        if (model && view.showStarDetails && model.stars.has(view.starId)) {
          onOpenStellarReport?.(model.system.systemId, view.starId);
        }
        break;
      case 'open':
        openConnection(Number(control.dataset.systemId));
        break;
      case 'body':
        selectBody(Number(control.dataset.bodyId), control.dataset.origin);
        break;
      case 'star':
        changeStar(Number(control.dataset.starId), control.dataset.origin);
        break;
      case 'moon-orbits':
        openMoonOrbits(Number(control.dataset.bodyId));
        break;
      case 'stellar-orbits':
        returnToStellarOrbits();
        break;
      case 'browse-star-bodies':
        browseStarBodies(Number(control.dataset.starId));
        break;
      case 'dossier': {
        const bodyId = Number(control.dataset.bodyId);
        if (model.byBody.has(bodyId)) onOpenDossier?.(model.system.systemId, bodyId);
        break;
      }
      case 'terraforming': {
        const body = model.byBody.get(Number(control.dataset.bodyId));
        if (body) onOpenTerraforming?.(model.system.systemId, body.bodyId, body.starId);
        break;
      }
      case 'colony': {
        const colonyId = Number(control.dataset.colonyId);
        if (model.colonies.some(colony => colony.colonyId === colonyId)) onOpenColony?.(colonyId);
        break;
      }
      case 'delete-note':
        if (control.form) void saveNote(control.form, true);
        break;
      case 'page-prev':
      case 'page-next': {
        const forward = control.dataset.systemAction === 'page-next';
        view.bodyPage += forward ? 1 : -1;
        refreshCatalogue();
        const panel = region('catalogue');
        const preferred = panel.querySelector('[data-system-action="' + control.dataset.systemAction + '"]:not(:disabled)');
        (preferred || panel.querySelector('.system-pagination button:not(:disabled)'))?.focus();
        break;
      }
    }
  }

  function sortTable(control) {
    if (!model) return;
    const { tableSort: key, tableSortScope: scope } = control.dataset;
    if (scope === 'catalogue' && Object.hasOwn(catalogueColumns, key)) {
      const panel = region(scope);
      const left = panel?.querySelector('.system-table-scroll')?.scrollLeft ?? 0;
      view.catalogueSort = nextSort(view.catalogueSort, key);
      view.bodyPage = 0;
      refreshCatalogue();
      const scroll = panel?.querySelector('.system-table-scroll');
      if (scroll) scroll.scrollLeft = left;
    } else if (scope === 'minerals' && Object.hasOwn(mineralColumns, key)) {
      const body = model.byBody.get(view.bodyId);
      const panel = region(scope);
      if (!body || !panel) return;
      view.mineralSort = nextSort(view.mineralSort, key);
      panel.innerHTML = mineralSummary(body, view.mineralSort);
    } else return;
    region(scope)?.querySelector('[data-table-sort="' + key + '"]')?.focus({ preventScroll: true });
  }

  function applyFilter(control) {
    const field = control.dataset.systemField;
    if (field === 'body-search') view.query = control.value;
    else if (field === 'body-group') view.group = control.value;
    else if (field === 'body-host') view.hostFilter = control.value ? Number(control.value) : null;
    else return;
    view.bodyPage = 0;
    refreshCatalogue();
  }

  async function saveNote(form, remove = false) {
    if (!model) return;
    const isBody = form.dataset.noteScope === 'body';
    const body = isBody ? model.byBody.get(view.bodyId) : null;
    if (isBody && !body) return;
    const scopeId = body ? 'body-' + body.bodyId : 'system-' + model.system.systemId;
    if (view.savingNotes.has(scopeId)) return;
    const input = form.elements.namedItem('note');
    const note = remove ? '' : input.value.trim();
    const savedSequence = sequence;
    const status = form.querySelector('[data-system-region="note-status"]');
    const buttons = form.querySelectorAll('button');
    const deleteButton = form.querySelector('[data-system-action="delete-note"]');
    view.savingNotes.add(scopeId);
    for (const button of buttons) button.disabled = true;
    input.readOnly = true;
    status.textContent = 'Saving…';
    status.removeAttribute('data-note-error');
    try {
      if (body) await request('mapSettings', { bodyNote: { bodyId: body.bodyId, note } });
      else await request('mapSettings', { annotation: { systemId: model.system.systemId, note } });
      if (sequence !== savedSequence) return;
      if (body) {
        body.note = note;
        view.bodyNoteDrafts.delete(body.bodyId);
      } else {
        view.note = note;
      }
      input.value = note;
      deleteButton.hidden = !note;
      status.textContent = note ? 'Note saved.' : 'Note deleted.';
      if (remove) input.focus({ preventScroll: true });
    } catch (error) {
      if (sequence !== savedSequence) return;
      status.textContent = error?.message || 'Unable to save the note.';
      status.setAttribute('data-note-error', '');
    } finally {
      if (sequence === savedSequence) {
        view.savingNotes.delete(scopeId);
        for (const button of buttons) button.disabled = false;
        input.readOnly = false;
      }
    }
  }

  function bind() {
    const signal = listeners.signal;
    container.addEventListener('click', event => activate(event.target), { signal });
    container.addEventListener('keydown', event => {
      if (!(event.target instanceof SVGGElement) || !['Enter', ' '].includes(event.key)) return;
      event.preventDefault();
      activate(event.target);
    }, { signal });
    container.addEventListener('input', event => {
      const control = event.target;
      if (control.dataset.systemField === 'body-search') applyFilter(control);
      else if (control.form?.dataset.noteScope === 'body' && model.byBody.has(view.bodyId)) view.bodyNoteDrafts.set(view.bodyId, control.value);
    }, { signal });
    container.addEventListener('change', event => {
      const control = event.target;
      if (control.dataset.systemField === 'select-system' && control.value) openConnection(Number(control.value));
      else if (control.dataset.systemField !== 'body-search') applyFilter(control);
    }, { signal });
    container.addEventListener('submit', event => {
      if (event.target.dataset.systemForm !== 'save-note') return;
      event.preventDefault();
      void saveNote(event.target);
    }, { signal });
  }

  async function mount(target, { systemId = null, bodyId = null, starId = null, focusNote = false } = {}) {
    destroy();
    if (!target) return;
    container = target;
    listeners = new AbortController();
    bind();
    const activeSequence = sequence;
    const loadingMessage = Number.isSafeInteger(systemId) ? 'Opening system…' : 'Loading discovered systems…';
    container.innerHTML = notice(loadingMessage);
    try {
      const [galaxy, result] = await Promise.all([
        request('galaxy'),
        Number.isSafeInteger(systemId) ? request('system', { systemId }) : Promise.resolve(null),
      ]);
      if (sequence !== activeSequence) return;
      const systems = [...(galaxy.systems ?? [])].sort((left, right) => left.name.localeCompare(right.name));
      if (!result?.system || galaxy.needsSync || result.needsSync) {
        container.innerHTML = pickSystem(systems, Boolean(onBack), galaxy.needsSync || result?.needsSync);
        return;
      }
      model = dataModel(result);
      view.bodyId = model.byBody.has(bodyId) ? bodyId : null;
      view.moonHostId = null;
      view.showStarDetails = view.bodyId === null && model.stars.has(starId);
      const bodyStarId = model.byBody.get(view.bodyId)?.starId;
      view.starId = view.showStarDetails ? starId : model.stars.has(bodyStarId) ? bodyStarId : model.stars.keys().next().value;
      view.query = '';
      view.group = 'all';
      view.hostFilter = null;
      view.bodyPage = 0;
      view.catalogueSort = null;
      view.mineralSort = null;
      view.note = result.note ?? '';
      view.bodyNoteDrafts = new Map();
      view.savingNotes = new Set();
      container.innerHTML = activeSystem(model, systems, view, Boolean(onBack));
      if (focusNote) {
        const scope = view.bodyId != null ? 'body' : 'system';
        container.querySelector('[data-note-scope="' + scope + '"] textarea')?.focus();
      } else {
        region(view.showStarDetails ? 'detail' : 'heading')?.focus({ preventScroll: true });
      }
    } catch (error) {
      if (sequence !== activeSequence) return;
      const fallback = await request('galaxy').catch(() => null);
      if (sequence !== activeSequence) return;
      const systems = fallback?.systems ?? [];
      container.innerHTML = notice(error?.message || 'The system could not be opened.', true) + pickSystem(systems, Boolean(onBack), fallback?.needsSync);
    }
  }

  return { mount, destroy };
}
