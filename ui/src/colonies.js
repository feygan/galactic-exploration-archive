import { escapeText as escape, icon } from './views.js';
import { commanderLink } from './commanders.js';
import { confirmDirectoryRemoval } from './directory-removal.js';
import { createGovernorPanel } from './governors.js';
import { nextSort, sortHeader, sortRows } from './table-sort.js';

const amount = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 3 });
const names = new Intl.Collator('en-GB', { numeric: true, sensitivity: 'base' });
const gameCalendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });
const syncCalendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const typeSources = { manual: 'Manual override', recorded: 'Recorded by Aurora', inferred: 'Inferred from facilities' };
const roleNames = { extraction: 'Mineral extraction', terraforming: 'Terraforming', research: 'Research',
  manufacturing: 'Industrial production', fuel: 'Fuel processing', shipbuilding: 'Shipbuilding', logistics: 'Transport and servicing',
  surveillance: 'Sensor coverage', defence: 'Service and defence support', administration: 'Administration',
  'residential-support': 'Habitation support' };
const amountTables = {
  typeEvidence: { label: 'Facility', withRoles: true },
  facilities: { label: 'Facility', withRoles: true },
  stockpiles: { label: 'Resource', withRoles: false },
};
const amountAccessors = { name: item => item.name, amount: item => item.amount, roles };

function numeric(value, suffix = '') {
  return Number.isFinite(value) ? amount.format(value) + suffix : '';
}

function date(value, formatter) {
  if (!value) return '';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : formatter.format(parsed);
}

function population(colony) {
  const value = colony.populationMillions ?? colony.population;
  return numeric(value, ' million');
}

function action(name, label, symbol = '', style = 'button', extra = '') {
  return `<button type="button" class="${style}" data-colony-action="${name}" ${extra}>${symbol ? icon(symbol, 16) : ''}<span>${escape(label)}</span></button>`;
}

function message(title, detail, retry = '') {
  return `<section class="widget colony-message" role="${retry ? 'alert' : 'status'}">
    <div class="widget-header">${icon(retry ? 'alert' : 'colonies', 18)}<h2>${escape(title)}</h2></div>
    <p>${escape(detail)}</p>${retry ? action(retry, 'Try again', 'refresh') : ''}</section>`;
}

function snapshotSummary(data) {
  const gameDate = date(data.gameDate, gameCalendar);
  const syncDate = date(data.syncedAt, syncCalendar);
  return `<section class="colony-snapshot" aria-label="Colony snapshot"><div class="colony-snapshot-name">
    ${icon('colonies', 23)}<div><strong>${numeric(data.colonies.length)} ${data.colonies.length === 1 ? 'colony' : 'colonies'}</strong>
    ${gameDate ? `<span>In-game date ${escape(gameDate)}</span>` : ''}</div></div>
    ${syncDate ? `<span>Synced ${escape(syncDate)}</span>` : ''}</section>`;
}

function location(colony) {
  return [...new Set([colony.systemName, colony.bodyName].filter(Boolean))].join(' · ');
}

function directoryRow(colony, selected) {
  const residents = (colony.populationMillions ?? colony.population) === 0 ? 'Unpopulated' : population(colony);
  const subtitle = [colony.removed ? 'Removed' : null, colony.type, residents].filter(Boolean).join(' · ');
  return `<li><button type="button" class="colony-directory-row" data-colony-action="select" data-colony-id="${colony.colonyId}"
    ${colony.colonyId === selected ? 'aria-current="true"' : ''}>
    <span>${icon(colony.capital ? 'stars' : 'colonies', 18)}</span>
    <span><strong>${escape(colony.name)}</strong>${subtitle ? `<small>${escape(subtitle)}</small>` : ''}</span>
    ${icon('chevron', 14)}</button></li>`;
}

function fieldList(fields) {
  const rows = fields.filter(([, value]) => value !== '' && value != null);
  return rows.length ? `<dl class="colony-facts">${rows.map(([key, value, commanderId, controls = '', linkAction]) =>
    `<div><dt>${escape(key)}</dt><dd>${linkAction ? action(linkAction, value, '', 'commander-link')
      : commanderLink(value, commanderId)}${controls}</dd></div>`).join('')}</dl>` : '';
}

function roles(item) {
  return (Array.isArray(item.roles) ? item.roles : []).map(role => typeof role === 'string' ? roleNames[role] ?? role : role?.name)
    .filter(Boolean).join(', ');
}

function amountsTableContents(items, scope, sort) {
  const { label, withRoles } = amountTables[scope];
  return `<thead><tr>${sortHeader(label, 'name', sort, { scope })}
    ${sortHeader(withRoles ? 'Count' : 'Quantity', 'amount', sort, { scope })}
    ${withRoles ? sortHeader('Function', 'roles', sort, { scope }) : ''}
    </tr></thead><tbody>${sortRows(items, sort, amountAccessors).map(item => `<tr><th scope="row">${escape(item.name)}</th>
    <td>${escape(numeric(item.amount, item.unit ? ' ' + item.unit : '') || 'Unavailable')}</td>
    ${withRoles ? `<td>${escape(roles(item) || '—')}</td>` : ''}</tr>`).join('')}</tbody>`;
}

function amountsTable(items, scope, sort) {
  return `<div class="colony-table-wrap"><table class="colony-table">${amountsTableContents(items, scope, sort)}</table></div>`;
}

function card(title, symbol, contents, key) {
  return `<section class="widget colony-card" aria-labelledby="colony-${key}-title"><div class="widget-header">
    ${icon(symbol, 18)}<h3 id="colony-${key}-title">${title}</h3></div>${contents}</section>`;
}

function overview(colony) {
  const governor = typeof colony.governor === 'string' ? colony.governor : colony.governor?.name;
  const sectorLink = Number.isSafeInteger(colony.sectorId) && colony.sectorId > 0 ? 'sector' : null;
  const facilities = colony.hasFacilities === false ? '0' : numeric(colony.installationTotal);
  return card('Colony overview', 'colonies', fieldList([
    ['Population', population(colony) || 'Unavailable'], ['Facilities', facilities || 'Unavailable'],
    ['Governor', governor || 'No governor recorded', governor ? colony.governorId : null, '<div data-colony-governor-control></div>'],
    ['Sector', colony.sectorName, null, '', sectorLink], ['Sector governor', colony.sectorGovernor, colony.sectorGovernorId],
    ['Political status', colony.politicalStatus], ['Species', colony.speciesName],
    ['Colony cost', numeric(colony.colonyCost)], ['Infrastructure', numeric(colony.infrastructure)],
    ['Available colonists', numeric(colony.availableColonists, ' million')], ['Unrest', numeric(colony.unrest)],
    ['Dominant terrain', colony.terrainName], ['Surface gravity', numeric(colony.gravityG, ' g')],
    ['Surface temperature', numeric(colony.surfaceTemperatureC, ' °C')], ['Ground survey', colony.groundSurvey],
  ]), 'overview');
}

function typeCard(colony, editor, canSuggest, sort) {
  const reasons = colony.typeEvidence ?? [];
  const typeExplanation = colony.typeDescription ? `<p class="colony-type-explanation">${escape(colony.typeDescription)}</p>` : '';
  const secondary = (colony.secondaryRoles ?? []).map(role => typeof role === 'string' ? role : role?.name).filter(Boolean);
  const provenance = typeSources[colony.typeSource];
  const pending = editor.pending ? 'disabled' : '';
  const editing = editor.open ? `<form class="colony-type-editor" data-colony-form="type">
    <label class="form-field"><span>Colony type</span><input name="type" maxlength="80" required value="${escape(editor.value)}" ${pending}></label>
    ${editor.reason ? `<p class="field-note">${escape(editor.reason)}</p>` : ''}
    <div class="colony-actions"><button type="submit" class="button button-primary" ${pending}>${editor.pending === 'save' ? 'Saving' : 'Save type'}</button>
    ${canSuggest ? action('suggest', editor.pending === 'suggest' ? 'Requesting suggestion' : 'Suggest with OpenAI', 'stars', 'button', pending) : ''}
    ${action('cancel', 'Cancel', '', 'button button-text', pending)}</div></form>` :
    `<div class="colony-actions">${action('edit', 'Edit type', 'sliders', 'button', pending)}
    ${colony.typeSource === 'manual' ? action('reset', 'Use automatic type', '', 'button button-text', pending) : ''}</div>`;
  return card('Colony type', 'sliders', `<div class="colony-type-title"><strong>${escape(colony.type || 'Unclassified')}</strong>
    ${provenance ? `<span>${escape(provenance)}</span>` : ''}</div>
    ${colony.typeSource === 'manual' && colony.automaticType ? `<p class="colony-muted">Automatic type <strong>${escape(colony.automaticType)}</strong></p>` : ''}
    ${typeExplanation}
    ${secondary.length ? `<p class="colony-muted">Other functions <strong>${escape(secondary.join(', '))}</strong></p>` : ''}
    ${reasons.length ? `<details class="colony-type-evidence"><summary>Facilities behind the automatic type</summary>${amountsTable(reasons, 'typeEvidence', sort)}</details>` : ''}
    ${editing}${editor.notice ? `<p class="colony-type-notice${editor.error ? ' colony-type-error' : ''}" role="${editor.error ? 'alert' : 'status'}">${escape(editor.notice)}</p>` : ''}`, 'type');
}

function facilitiesCard(colony, sort) {
  const facilities = colony.facilities ?? [];
  const empty = colony.hasFacilities === false ? 'No facilities recorded.' : 'Facility details are unavailable.';
  return card('Facilities', 'colonies', facilities.length ? amountsTable(facilities, 'facilities', sort) : `<p class="colony-muted">${empty}</p>`, 'facilities');
}

function stockpilesCard(colony, sort) {
  const items = colony.stockpiles;
  if (!Array.isArray(items) || !items.length) return '';
  return card('Stockpiles', 'database', amountsTable(items, 'stockpiles', sort), 'stockpiles');
}

function shipyardsCard(colony) {
  const yards = colony.shipyards;
  if (!Array.isArray(yards) || !yards.length) return '';
  const list = yards.map(yard => `<li><strong>${escape(yard.name)}</strong><span>${escape([
    yard.type, numeric(yard.capacityTons ?? yard.capacity, ' t'), numeric(yard.slipways, ' slipways'),
  ].filter(Boolean).join(' · '))}</span></li>`).join('');
  return card('Shipyards', 'fleet', `<ul class="colony-shipyards">${list}</ul>`, 'shipyards');
}

function detailMarkup(colony, editor, canSuggest, canTerraform, tableSorts) {
  const subtitle = [location(colony), colony.removed ? 'Removed from directory' : null].filter(Boolean).join(' · ');
  return `<section class="widget colony-detail-banner" aria-labelledby="colony-name"><div class="colony-detail-title">
    <div class="colony-title-icon">${icon(colony.capital ? 'stars' : 'colonies', 24)}</div>
    <div><h2 id="colony-name" tabindex="-1">${escape(colony.name)}</h2>${subtitle ? `<p>${escape(subtitle)}</p>` : ''}</div>
    </div><div class="colony-actions">
    ${action('report', 'Colony reports', 'reports', 'button button-primary')}${action('artwork', 'Colony artwork', 'image')}
    ${Number.isSafeInteger(colony.systemId) ? action('system', 'Open system', 'system', 'button button-text') : ''}
    ${Number.isSafeInteger(colony.systemId) && Number.isSafeInteger(colony.bodyId) ? action('body', 'Open host body', 'planet', 'button button-text') : ''}
    ${canTerraform && Number.isSafeInteger(colony.bodyId) ? action('terraforming', 'Plan terraforming', 'terraforming') : ''}
    ${colony.removed ? action('restore', 'Restore colony', 'refresh', 'button button-text')
      : action('delete', 'Delete colony', 'close', 'button button-text')}
    </div></section><div class="colony-detail-grid">${overview(colony)}${typeCard(colony, editor, canSuggest, tableSorts.typeEvidence)}</div>
    <section class="widget colony-card colony-governor-panel" id="colony-governor-panel"
      aria-labelledby="colony-governor-title" data-colony-governor-panel hidden></section>
    ${facilitiesCard(colony, tableSorts.facilities)}<div class="colony-detail-grid colony-extra">
    ${stockpilesCard(colony, tableSorts.stockpiles)}${shipyardsCard(colony)}</div>`;
}

export function createColoniesView({
  request, onOpenSystem, onOpenReport, onOpenArtwork, onSelect, onOpenCommander, onOpenSector, onOpenTerraforming,
}) {
  const governorPicker = createGovernorPanel({ request });
  const tableSorts = {};
  let root, list, detailPanel, key, data, colony, selected, selectedInput, canSuggest, campaign, governorAppointment;
  let directoryRequest = 0, recordRequest = 0;
  let query = '', systemFilter = '';
  let showRemoved = false, removalPending = false, directoryNotice;
  let editor = {};

  function matchingColonies() {
    const term = query.trim().toLocaleLowerCase();
    return data.colonies.filter(item => (!systemFilter || (item.systemName || 'System unavailable') === systemFilter) &&
      [item.name, item.type, item.bodyName, item.systemName].filter(Boolean).join(' ').toLocaleLowerCase().includes(term));
  }

  function renderDirectory() {
    const filtered = matchingColonies();
    const groups = Map.groupBy(filtered, item => item.systemName || 'System unavailable');
    list.innerHTML = filtered.length ? [...groups.entries()].map(([name, colonies]) => `<section class="colony-directory-group">
      <h3>${escape(name)}</h3><ul>${colonies.map(item => directoryRow(item, selected)).join('')}</ul></section>`).join('') :
      `<p class="colony-muted">${data.colonies.length ? 'No colonies match this search.' : 'No colonies are shown for this civilisation.'}</p>`;
  }

  function drawDetail() {
    detailPanel.innerHTML = detailMarkup(colony, editor, canSuggest, typeof onOpenTerraforming === 'function', tableSorts);
    governorPicker.mount(detailPanel, colony, governorAppointment);
  }

  function showDirectoryNotice(text, failed = false) {
    directoryNotice = { text, failed };
    const line = root.querySelector('[data-colony-region="notice"]');
    line.setAttribute('role', failed ? 'alert' : 'status');
    line.classList.toggle('colony-type-error', failed);
    line.textContent = text;
    line.hidden = !text;
  }

  async function select(id, focus = false) {
    selected = id;
    onSelect?.(id ?? null);
    colony = null;
    governorPicker.reset();
    governorAppointment = null;
    editor = {};
    const token = ++recordRequest;
    renderDirectory();
    if (!Number.isSafeInteger(id)) {
      detailPanel.innerHTML = message('Colony details', 'Choose a colony from the directory.');
      return;
    }
    detailPanel.innerHTML = message('Loading colony', 'Reading colony details from the last sync.');
    try {
      const response = await request('colony', { colonyId: id });
      if (token !== recordRequest) return;
      if (response.status !== 'ready' || !response.colony) {
        detailPanel.innerHTML = message('Colony record unavailable', 'Sync your Aurora save to update this record.');
        return;
      }
      colony = response.colony;
      governorAppointment = response.governorAppointment ?? colony.governorAppointment ?? null;
      drawDetail();
      if (focus) detailPanel.querySelector('#colony-name')?.focus();
    } catch (error) {
      if (token === recordRequest) detailPanel.innerHTML = message('Unable to load colony', error.message, 'retry-record');
    }
  }

  async function load(focusFilter = false) {
    const token = ++directoryRequest;
    recordRequest++;
    colony = null;
    governorPicker.reset();
    root.innerHTML = message('Loading colonies', 'Reading the latest colony snapshot.');
    try {
      const result = await request('colonies', { showRemoved });
      if (token !== directoryRequest) return;
      if (result.status === 'syncRequired') {
        root.innerHTML = message('Awaiting colony records', 'Save your game in Aurora and select Sync to import colony records.');
        return;
      }
      if (result.status !== 'ready') {
        root.innerHTML = message('Colony records unavailable', 'This snapshot has no supported colony records.');
        return;
      }
      data = result;
      if (!data.hasRemoved) showRemoved = false;
      data.colonies.sort((left, right) => names.compare(left.systemName || '', right.systemName || '') || names.compare(left.name, right.name));
      const systems = [...new Set(data.colonies.map(item => item.systemName || 'System unavailable'))];
      if (!systems.includes(systemFilter)) systemFilter = '';
      root.innerHTML = `${snapshotSummary(data)}<div class="colony-layout">
        <section class="widget colony-directory" aria-labelledby="colony-directory-title"><div class="widget-header">
          ${icon('search', 18)}<h2 id="colony-directory-title">Colony directory</h2></div>
          <label class="form-field"><span>Find a colony</span><input type="search" data-colony-field="search" value="${escape(query)}"></label>
          ${systems.length > 1 ? `<label class="form-field"><span>System</span><select data-colony-field="system">
            <option value="">All systems</option>${systems.map(name => `<option ${name === systemFilter ? 'selected' : ''}>${escape(name)}</option>`).join('')}
          </select></label>` : ''}
          ${data.hasRemoved ? `<label class="check-line"><input type="checkbox" data-colony-field="show-removed"
            ${showRemoved ? 'checked' : ''}> Show removed colonies</label>` : ''}
          <p class="colony-type-notice" data-colony-region="notice" role="status" hidden></p>
          <div class="colony-directory-list" data-colony-region="directory"></div>
        </section><div class="colony-detail" data-colony-region="detail"></div></div>
        <dialog class="dossier-dialog" aria-labelledby="colony-removal-title" data-colony-removal-dialog></dialog>`;
      list = root.querySelector('[data-colony-region="directory"]');
      detailPanel = root.querySelector('[data-colony-region="detail"]');
      if (directoryNotice) showDirectoryNotice(directoryNotice.text, directoryNotice.failed);
      const requested = selectedInput ?? selected;
      const colonyId = data.colonies.some(item => item.colonyId === requested) ? requested : matchingColonies()[0]?.colonyId;
      void select(colonyId);
      if (focusFilter) (root.querySelector('[data-colony-field="show-removed"]') ?? root.querySelector('[data-colony-field="search"]'))?.focus();
    } catch (error) {
      if (token === directoryRequest) root.innerHTML = message('Unable to load colonies', error.message, 'retry-directory');
    }
  }

  async function setRemoved(item, removed) {
    if (removalPending) return;
    const token = directoryRequest;
    removalPending = true;
    showDirectoryNotice(removed ? 'Deleting colony from the directory.' : 'Restoring colony to the directory.');
    try {
      await request('setColonyRemoved', { colonyId: item.colonyId, removed });
      if (token !== directoryRequest) return;
      removalPending = false;
      selectedInput = null;
      showDirectoryNotice(item.name + (removed ? ' was removed from the directory.' : ' was restored to the directory.'));
      void load(true);
    } catch (error) {
      if (token !== directoryRequest) return;
      removalPending = false;
      showDirectoryNotice(error.message || 'The colony directory could not be updated.', true);
    }
  }

  async function changeType(type) {
    const token = recordRequest;
    editor = { ...editor, notice: '', error: false, pending: 'save' };
    drawDetail();
    try {
      const response = await request('setColonyType', { colonyId: colony.colonyId, type });
      if (token !== recordRequest) return;
      colony = response.colony;
      const index = data.colonies.findIndex(item => item.colonyId === colony.colonyId);
      if (index >= 0) data.colonies[index] = colony;
      editor = { notice: type == null ? 'Automatic colony type restored.' : 'Colony type saved.' };
      renderDirectory();
    } catch (error) {
      if (token !== recordRequest) return;
      editor = { ...editor, pending: '', notice: error.message, error: true };
    }
    drawDetail();
    detailPanel.querySelector(editor.open ? 'input[name="type"]' : '[data-colony-action="edit"]')?.focus({ preventScroll: true });
  }

  async function suggestType() {
    const token = recordRequest;
    editor = { ...editor, pending: 'suggest', notice: '', error: false };
    drawDetail();
    try {
      const response = await request('suggestColonyType', { colonyId: colony.colonyId });
      if (token !== recordRequest) return;
      editor = { ...editor, value: response.type, reason: response.reason, pending: '' };
    } catch (error) {
      if (token !== recordRequest) return;
      editor = { ...editor, pending: '', notice: error.message, error: true };
    }
    drawDetail();
    detailPanel.querySelector('input[name="type"]')?.focus({ preventScroll: true });
  }

  function click(event) {
    const header = event.target.closest('[data-table-sort]');
    if (header) {
      const { tableSort: column, tableSortScope: scope } = header.dataset;
      if (colony && Object.hasOwn(amountTables, scope) && Object.hasOwn(amountAccessors, column)) {
        const table = header.closest('table');
        tableSorts[scope] = nextSort(tableSorts[scope], column);
        table.innerHTML = amountsTableContents(colony[scope], scope, tableSorts[scope]);
        table.querySelector(`[data-table-sort="${column}"]`)?.focus({ preventScroll: true });
      }
      return;
    }
    const commander = event.target.closest('[data-commander-link]');
    if (commander) {
      onOpenCommander?.(Number(commander.dataset.commanderLink));
      return;
    }
    const button = event.target.closest('[data-colony-action]');
    if (!button || button.disabled) return;
    const actionName = button.dataset.colonyAction;
    if (actionName === 'select') {
      selectedInput = null;
      void select(Number(button.dataset.colonyId), true);
      return;
    }
    if (actionName === 'retry-directory') void load();
    if (actionName === 'retry-record') void select(selected, true);
    if (!colony) return;
    if (actionName === 'system') onOpenSystem?.(colony.systemId);
    if (actionName === 'sector') onOpenSector?.(colony.sectorId);
    if (actionName === 'body') onOpenSystem?.(colony.systemId, colony.bodyId);
    if (actionName === 'report') onOpenReport?.(colony.colonyId);
    if (actionName === 'artwork') onOpenArtwork?.('colony', colony.colonyId);
    if (actionName === 'terraforming') onOpenTerraforming?.(colony.systemId, colony.bodyId, colony.starId);
    if (actionName === 'delete' && !removalPending) {
      const item = colony;
      confirmDirectoryRemoval(root.querySelector('[data-colony-removal-dialog]'), {
        item: 'colony', showRemovedLabel: 'Show removed colonies', name: item.name,
      }, () => { void setRemoved(item, true); });
    }
    if (actionName === 'restore') void setRemoved(colony, false);
    if (actionName === 'reset') void changeType(null);
    if (actionName === 'suggest') void suggestType();
    if (actionName === 'edit' || actionName === 'cancel') {
      editor = actionName === 'edit' ? { open: true, value: colony.type || '' } : {};
      drawDetail();
      detailPanel.querySelector(editor.open ? 'input[name="type"]' : '[data-colony-action="edit"]')?.focus({ preventScroll: true });
    }
  }

  function input(event) {
    const control = event.target;
    if (control.dataset.colonyField === 'search') {
      query = control.value;
      renderDirectory();
    } else if (control.name === 'type' && editor.open) editor.value = control.value;
  }

  function change(event) {
    const field = event.target.dataset.colonyField;
    if (field === 'system') {
      systemFilter = event.target.value;
      renderDirectory();
    } else if (field === 'show-removed') {
      if (removalPending) {
        event.target.checked = showRemoved;
        return;
      }
      showRemoved = event.target.checked;
      void load(true);
    }
  }

  function submit(event) {
    if (event.target.dataset.colonyForm !== 'type') return;
    event.preventDefault();
    const type = new FormData(event.target).get('type').trim();
    if (colony && !editor.pending && type) void changeType(type);
  }

  function unmount() {
    root?.removeEventListener('click', click);
    root?.removeEventListener('input', input);
    root?.removeEventListener('change', change);
    root?.removeEventListener('submit', submit);
    directoryRequest++;
    recordRequest++;
    governorPicker.reset();
    root = null;
    colony = null;
    data = null;
    removalPending = false;
    directoryNotice = null;
  }

  return {
    mount(container, { revision, colonyId, campaignKey, showEmptyColonies, allowTypeSuggestion, revealColony }) {
      const nextKey = JSON.stringify([revision, colonyId, campaignKey, showEmptyColonies, allowTypeSuggestion]);
      if (root === container && key === nextKey) return;
      unmount();
      root = container;
      key = nextKey;
      selectedInput = colonyId;
      if (revealColony || campaign !== campaignKey) {
        query = '';
        systemFilter = '';
      }
      if (campaign !== campaignKey) showRemoved = false;
      campaign = campaignKey;
      canSuggest = allowTypeSuggestion;
      root.addEventListener('click', click);
      root.addEventListener('input', input);
      root.addEventListener('change', change);
      root.addEventListener('submit', submit);
      void load();
    },
    unmount,
  };
}
