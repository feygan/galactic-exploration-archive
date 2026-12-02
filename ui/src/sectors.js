import { commanderLink } from './commanders.js';
import { createGovernorPanel } from './governors.js';
import { escapeText as escape, icon } from './views.js';
import { nextSort, sortHeader, sortRows } from './table-sort.js';

const numbers = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 3 });
const names = new Intl.Collator('en-GB', { numeric: true, sensitivity: 'base' });
const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });
const validId = value => Number.isSafeInteger(value) && value > 0;
const colonyAccessors = {
  name: colony => colony.name,
  system: colony => colony.systemName,
  type: colony => colony.type,
  population: colony => colony.populationMillions,
  governor: colony => colony.governor,
};

function quantity(value, singular, plural = singular + 's') {
  return Number.isFinite(value) ? numbers.format(value) + ' ' + (value === 1 ? singular : plural) : '';
}

function gameDate(value) {
  const date = new Date(value);
  return value && !Number.isNaN(date.valueOf()) ? calendar.format(date) : '';
}

function action(name, label, symbol, id) {
  return `<button type="button" class="button" data-sector-action="${name}"${validId(id) ? ` data-record-id="${id}"` : ''}>
    ${icon(symbol, 16)}<span>${escape(label)}</span></button>`;
}

function link(name, label, id) {
  return validId(id) ? `<button type="button" class="commander-link" data-sector-action="${name}" data-record-id="${id}">
    ${escape(label)}</button>` : escape(label);
}

function message(title, detail, retry) {
  return `<section class="widget sector-message" role="${retry ? 'alert' : 'status'}">
    <div class="widget-header">${icon(retry ? 'alert' : 'sectors', 18)}<h2>${escape(title)}</h2></div>
    <p>${escape(detail)}</p>${retry ? action(retry, 'Try again', 'refresh') : ''}</section>`;
}

function failure(error) {
  return String(error?.message || 'The Archive could not read the sector snapshot.')
    .replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
}

function sectorRow(sector, selected) {
  const counts = [quantity(sector.systemCount, 'system'), quantity(sector.colonyCount, 'colony', 'colonies')].filter(Boolean);
  return `<li><button type="button" class="sector-entry" data-sector-action="select" data-record-id="${sector.sectorId}"
    ${selected === sector.sectorId ? 'aria-current="true"' : ''}>
    <span class="sector-entry-symbol">${icon('sectors', 18)}</span>
    <span><strong>${escape(sector.name)}</strong>${counts.length ? `<small>${escape(counts.join(' · '))}</small>` : ''}</span>
    ${icon('chevron', 14)}</button></li>`;
}

function card(title, symbol, id, contents) {
  return `<section class="widget sector-card" aria-labelledby="${id}">
    <div class="widget-header">${icon(symbol, 18)}<h3 id="${id}">${title}</h3></div>${contents}</section>`;
}

function missing(text) {
  return `<p class="sector-muted">${escape(text)}</p>`;
}

function metrics(sector) {
  const counts = [['Systems', sector.systemCount], ['Colonies', sector.colonyCount],
    ['Colonies with surface residents', sector.inhabitedColonyCount], ['Surface population (millions)', sector.populationMillions]];
  return `<dl class="sector-metrics">${counts.map(([label, value]) => `<div><dt>${label}</dt>
    <dd${Number.isFinite(value) ? '' : ' class="sector-unknown"'}>${Number.isFinite(value) ? numbers.format(value) : 'Unavailable'}</dd></div>`
  ).join('')}</dl>`;
}

function administration(sector) {
  const hq = sector.headquarters;
  const governor = sector.currentGovernor;
  const rating = Number.isFinite(sector.requirement) ? 'A' + numbers.format(sector.requirement) : '';
  const bonuses = (governor?.bonuses || []).filter(bonus => Number.isFinite(bonus.effectiveValue));
  const hqName = hq?.name || hq?.bodyName || hq?.systemName;
  const hqSystem = hq?.systemName && hq.systemName !== hqName ? hq.systemName : '';
  return card('Administration', 'commanders', 'sector-administration', `<dl class="sector-facts">
    <div><dt>Headquarters</dt><dd>${hqName ? link('colony', hqName, hq.linkAvailable === false ? null : hq.colonyId) : 'Headquarters unavailable'}
      ${hqSystem ? `<span class="sector-muted">${link('system', hqSystem, hq.systemId)}</span>` : ''}</dd></div>
    <div><dt>Governor in Aurora</dt><dd>${governor?.name ? commanderLink(governor.name, governor.commanderId)
      : sector.coverage?.governor ? 'Vacant' : 'Governor unavailable'}
      ${Number.isFinite(governor?.administrationRating) ? `<span class="sector-muted">Administration rating A${numbers.format(governor.administrationRating)}</span>` : ''}</dd></div>
    ${bonuses.length ? `<div><dt>Sector-wide governor bonuses</dt>
      <dd class="sector-governor-bonuses">${bonuses.map(bonus =>
        `<span>${escape(bonus.name)} ${numbers.format(bonus.effectiveValue)}${escape(bonus.unit)}</span>`).join('')}</dd></div>` : ''}
    ${rating ? `<div><dt>Minimum administration rating</dt><dd>${rating}</dd></div>` : ''}</dl>
    <div data-sector-governor-control></div>
    ${sector.blocked ? missing(sector.blocked) : ''}`);
}

function roles(sector) {
  const included = (sector.roles || []).filter(role => role.label && Number.isFinite(role.colonyCount));
  return card('Colony roles', 'colonies', 'sector-roles', included.length
    ? `<dl class="sector-facts sector-role-counts">${included.map(role => `<div>
      <dt>${escape(role.label)}</dt><dd>${escape(quantity(role.colonyCount, 'colony', 'colonies'))}</dd></div>`).join('')}</dl>`
    : missing(sector.coverage?.colonies ? 'No colony roles recorded.' : 'Colony role data is unavailable.'));
}

function systems(sector) {
  const matching = sector.systems || [];
  return card('Member systems', 'system', 'sector-systems', matching.length
    ? `<ul class="sector-systems">${matching.map(system => `<li>
      ${link('system', system.name, system.systemId)}
      <span class="sector-muted">${escape(quantity(system.colonyCount, 'colony', 'colonies'))}</span></li>`).join('')}</ul>`
    : missing(sector.coverage?.membership ? 'No member systems recorded.' : 'System membership is unavailable.'));
}

function colonyTableContents(sector, sort) {
  return `<thead><tr>
    ${sortHeader('Colony', 'name', sort)}${sortHeader('System', 'system', sort)}${sortHeader('Type', 'type', sort)}
    ${sortHeader('Surface population (millions)', 'population', sort, { className: 'sector-number' })}
    ${sortHeader('Governor', 'governor', sort)}</tr></thead>
    <tbody>${sortRows(sector.colonies, sort, colonyAccessors).map(colony => `<tr><th scope="row">${link('colony', colony.name, colony.linkAvailable === false ? null : colony.colonyId)}
    ${colony.colonyId === sector.headquarters?.colonyId ? '<small>Headquarters</small>' : ''}</th>
    <td>${colony.systemName ? link('system', colony.systemName, colony.systemId) : '—'}</td>
    <td>${escape(colony.type || '—')}</td>
    <td class="sector-number">${Number.isFinite(colony.populationMillions) ? numbers.format(colony.populationMillions) : '—'}</td>
    <td>${colony.governor ? commanderLink(colony.governor, colony.governorId) : '—'}</td></tr>`).join('')}</tbody>`;
}

function colonies(sector, sort) {
  return card('Member colonies', 'colonies', 'sector-colonies', sector.colonies?.length
    ? `<div class="sector-table-wrap"><table class="sector-table" aria-labelledby="sector-colonies">${colonyTableContents(sector, sort)}</table></div>`
    : missing(sector.coverage?.colonies ? 'No colonies recorded in this sector.' : 'Member colony data is unavailable.'));
}

function sectorDetails(sector, date, colonySort) {
  const observed = gameDate(date);
  return `<section class="widget sector-hero" aria-labelledby="sector-name"><div class="sector-hero-header">
    <div class="sector-identity"><span class="sector-emblem">${icon('sectors', 28)}</span><div>
      <h2 id="sector-name" tabindex="-1">${escape(sector.name)}</h2>
      ${observed ? `<p class="sector-muted">Aurora snapshot · ${escape(observed)}</p>` : ''}</div></div>
    <div class="sector-actions">${action('report', 'Sector reports', 'reports')}${action('artwork', 'Sector artwork', 'image')}</div>
  </div>${metrics(sector)}</section>
  <div class="sector-detail-grid">${administration(sector)}${roles(sector)}</div>
  <section class="widget sector-card colony-card colony-governor-panel" id="sector-governor-panel"
    aria-labelledby="sector-governor-title" data-sector-governor-panel hidden></section>
  ${systems(sector)}${colonies(sector, colonySort)}`;
}

export function createSectorsView({ request, onSelect, onOpenSystem, onOpenColony, onOpenCommander, onOpenReport, onOpenArtwork }) {
  const governorPicker = createGovernorPanel({ request, scope: 'sector' });
  let root, directory, details, sectors, sector, selected, version, campaign, colonySort;
  let query = '';
  let directoryRequest = 0, detailRequest = 0;

  function renderDirectory() {
    const text = query.trim().toLowerCase();
    const matches = sectors.filter(item => [item.name, item.headquarters?.name, item.headquarters?.systemName]
      .filter(Boolean).some(value => value.toLowerCase().includes(text)));
    directory.innerHTML = matches.length ? `<ul>${matches.map(item => sectorRow(item, selected)).join('')}</ul>`
      : missing('No sectors match this search.');
  }

  async function select(id, focus = false) {
    selected = id;
    onSelect?.(id);
    sector = null;
    governorPicker.reset();
    const token = ++detailRequest;
    renderDirectory();
    details.innerHTML = message('Loading sector', 'Reading the selected sector from the last sync.');
    try {
      const datum = await request('sector', { sectorId: id });
      if (token !== detailRequest) return;
      if (datum.status !== 'ready' || !datum.sector) {
        details.innerHTML = message('Sector unavailable', 'Sync your Aurora save to update sector records.');
        return;
      }
      sector = datum.sector;
      details.innerHTML = sectorDetails(sector, datum.gameDate, colonySort);
      governorPicker.mount(details, sector, datum.sectorAppointment);
      if (focus) details.querySelector('#sector-name')?.focus();
    } catch (error) {
      if (token === detailRequest) details.innerHTML = message('Unable to load sector', failure(error), 'retry-detail');
    }
  }

  async function load() {
    const token = ++directoryRequest;
    detailRequest++;
    governorPicker.reset();
    sector = null;
    root.innerHTML = message('Loading sectors', 'Reading the latest sector snapshot.');
    try {
      const datum = await request('sectors');
      if (token !== directoryRequest) return;
      if (datum.status === 'syncRequired') {
        root.innerHTML = message('Awaiting sector records', 'Save in Aurora and select Sync to import your sectors.');
        return;
      }
      if (datum.status !== 'ready') {
        root.innerHTML = message('Sector records unavailable', 'The current save does not expose supported sector records.');
        return;
      }
      sectors = datum.sectors.filter(item => validId(item.sectorId)).sort((left, right) => names.compare(left.name, right.name));
      if (!sectors.length) {
        root.innerHTML = message('No sectors recorded', 'Create a sector in Aurora, save the game, then select Sync.');
        return;
      }
      root.innerHTML = `<div class="sector-layout">
        <section class="widget sector-directory" aria-labelledby="sector-directory-title">
          <div class="widget-header">${icon('search', 18)}<h2 id="sector-directory-title">Sector directory</h2></div>
          <p class="sector-muted">${quantity(sectors.length, 'sector')}</p>
          <label class="form-field"><span>Find a sector</span><input type="search" data-sector-search value="${escape(query)}"></label>
          <div data-sector-directory></div>
        </section><div class="sector-detail" data-sector-detail></div></div>`;
      directory = root.querySelector('[data-sector-directory]');
      details = root.querySelector('[data-sector-detail]');
      void select(sectors.some(item => item.sectorId === selected) ? selected : sectors[0].sectorId);
    } catch (error) {
      if (token === directoryRequest) root.innerHTML = message('Unable to load sectors', failure(error), 'retry-directory');
    }
  }

  function click(event) {
    const header = event.target.closest('[data-table-sort]');
    if (header) {
      const key = header.dataset.tableSort;
      if (sector && Object.hasOwn(colonyAccessors, key)) {
        const table = header.closest('table');
        colonySort = nextSort(colonySort, key);
        table.innerHTML = colonyTableContents(sector, colonySort);
        table.querySelector(`[data-table-sort="${key}"]`)?.focus({ preventScroll: true });
      }
      return;
    }
    const officer = event.target.closest('[data-commander-link]');
    if (officer) {
      onOpenCommander?.(Number(officer.dataset.commanderLink));
      return;
    }
    const button = event.target.closest('[data-sector-action]');
    if (!button) return;
    const id = Number(button.dataset.recordId);
    switch (button.dataset.sectorAction) {
      case 'select': if (validId(id) && selected !== id) void select(id, true); break;
      case 'retry-directory': void load(); break;
      case 'retry-detail': void select(selected, true); break;
      case 'system': if (validId(id)) onOpenSystem?.(id); break;
      case 'colony': if (validId(id)) onOpenColony?.(id); break;
      case 'report': if (sector) onOpenReport?.(sector.sectorId); break;
      case 'artwork': if (sector) onOpenArtwork?.('sector', sector.sectorId); break;
    }
  }

  function input(event) {
    if (!event.target.matches('[data-sector-search]')) return;
    query = event.target.value;
    renderDirectory();
  }

  function unmount() {
    root?.removeEventListener('click', click);
    root?.removeEventListener('input', input);
    directoryRequest++;
    detailRequest++;
    governorPicker.reset();
    root = directory = details = sectors = sector = null;
  }

  return {
    mount(container, { revision, campaignKey, sectorId, revealSector }) {
      const key = JSON.stringify([revision, campaignKey]);
      if (root === container && version === key) {
        if (revealSector && sectors?.some(item => item.sectorId === sectorId)) {
          query = '';
          root.querySelector('[data-sector-search]').value = '';
          void select(sectorId);
        }
        return;
      }
      unmount();
      root = container;
      version = key;
      if (campaign !== campaignKey || revealSector) query = '';
      campaign = campaignKey;
      selected = sectorId;
      root.addEventListener('click', click);
      root.addEventListener('input', input);
      void load();
    },
    unmount,
  };
}
