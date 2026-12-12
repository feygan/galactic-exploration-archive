import { escapeText, eventCategoryOptions } from './views.js';

const dateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });
function formatDate(value) {
  if (!value) return 'Undated';
  const date = new Date(String(value).length === 10 ? value + 'T00:00:00Z' : value);
  return Number.isNaN(date.getTime()) ? 'Undated' : dateFormat.format(date);
}
const tabs = { timeline: 'Timeline', journal: 'Exploration journal', milestones: 'Milestones' };
const origins = {
  'aurora-discovery': 'Aurora discovery record',
  'aurora-log': 'Aurora event log',
  'sync-observation': 'Observed during sync',
  manual: 'Player milestone',
};
const e = escapeText;
const playerMilestone = record => record.kind === 'milestone' && record.provenance === 'manual';
const option = ({ id, label }, selected) => `<option value="${e(id)}" ${String(id) === String(selected) ? 'selected' : ''}>${e(label)}</option>`;
const action = (name, label, id = '', classes = 'button-secondary') => `<button type="button" class="button ${classes}" data-history-action="${e(name)}" data-history-id="${e(id)}">${e(label)}</button>`;

function renderMap(map, mini = false) {
  const systems = map.systems.filter(({ x, y }) => Number.isFinite(x) && Number.isFinite(y));
  const missing = map.systems.length - systems.length;
  if (!systems.length) return '<p class="history-map-unavailable">No galaxy positions stored.</p>';
  const left = Math.min(...systems.map(system => system.x));
  const top = Math.min(...systems.map(system => system.y));
  const width = Math.max(...systems.map(system => system.x - left));
  const height = Math.max(...systems.map(system => system.y - top));
  const scale = width || height ? Math.min(width ? 530 / width : Infinity, height ? 305 / height : Infinity) : 1;
  const points = new Map(systems.map(system => [system.systemId, {
    x: 350 + (system.x - left - width / 2) * scale,
    y: 195 + (system.y - top - height / 2) * scale,
  }]));
  const links = new Set();
  let lines = '';
  for (const { fromSystemId, toSystemId } of map.connections) {
    const key = [fromSystemId, toSystemId].sort().join(':');
    if (links.has(key)) continue;
    links.add(key);
    const from = points.get(fromSystemId), to = points.get(toSystemId);
    if (from && to) lines += `<line x1="${from.x}" y1="${from.y}" x2="${to.x}" y2="${to.y}"/>`;
  }
  return `<svg class="history-map${mini ? ' history-map-mini' : ''}" viewBox="0 0 700 390" role="img" aria-label="${mini ? 'Miniature galaxy map' : 'Saved galaxy map'}"><g class="history-map-links">${lines}</g>${systems.map(system => {
    const { x, y } = points.get(system.systemId);
    return `<g><circle cx="${x}" cy="${y}" r="${mini ? 12 : 5}"/>${mini ? '' : `<text x="${x + 10}" y="${y - 7}">${e(system.name)}</text>`}</g>`;
  }).join('')}</svg>${missing && !mini ? `<p class="history-map-unavailable">${missing} ${missing === 1 ? 'system has' : 'systems have'} no stored position in this snapshot.</p>` : ''}`;
}

export function createHistoryView({ request, onOpenSystem, onOpenEvent, onOpenEventReport, onChanged }) {
  let root, revision, model, selected, activeTab = 'timeline', filter = {}, epoch = 0;
  let busy = false, error = '', feedback = '', map = null, create = false, page = 0;
  const snapshotRequests = new Map();
  let snapshotQueue = Promise.resolve();
  let previews = null;

  function loadSnapshot(id) {
    if (!snapshotRequests.has(id)) {
      if (snapshotRequests.size >= 40) snapshotRequests.delete(snapshotRequests.keys().next().value);
      const result = snapshotQueue.then(() => request('historyMap', { snapshotId: id }));
      snapshotQueue = result.catch(() => {});
      snapshotRequests.set(id, result);
      result.catch(() => snapshotRequests.delete(id));
    }
    return snapshotRequests.get(id);
  }

  function observePreviews() {
    previews?.disconnect();
    if (activeTab !== 'milestones' || !model.snapshots.length) return;
    previews = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const preview = entry.target;
        previews.unobserve(preview);
        void loadSnapshot(preview.dataset.historyPreview).then(snapshot => {
          if (preview.isConnected) preview.innerHTML = renderMap(snapshot, true);
        }).catch(() => {
          if (preview.isConnected) preview.textContent = 'Preview unavailable.';
        });
      }
    }, { rootMargin: '100px' });
    for (const preview of root.querySelectorAll('[data-history-preview]')) previews.observe(preview);
  }

  function entry(record) {
    const location = record.systemName ? `<span>${e(record.systemName)}</span>` : '';
    const provenance = origins[record.provenance] || '';
    const category = record.typeLabel || model.categories.find(({ id }) => id === record.kind)?.label;
    const date = `<time datetime="${e(record.gameDate)}">${e(formatDate(record.gameDate))}</time>`;
    const system = Number.isSafeInteger(record.systemId) ? action('system', 'Open system', record.systemId, 'button-text') : '';
    const eventRecord = record.kind === 'discovery' ? record : null;
    const links = activeTab === 'milestones' ? (record.snapshotId ? action('map', 'View saved map', record.snapshotId) : '') +
      (eventRecord ? action('event', 'Event record', eventRecord.id, 'button-text') : '') +
      (eventRecord?.reportCount ? action('report', 'Open report', eventRecord.id) : '') :
      action('event', 'Event record', record.id, 'button-text') + (record.reportCount ? action('report', 'Open report', record.id) : '');
    const file = activeTab !== 'milestones' || eventRecord ? action('file', 'File in Government Records', record.id) : '';
    const remove = activeTab === 'milestones' && playerMilestone(record) && !create ?
      action('delete', 'Delete milestone', record.id, 'button-text') : '';
    return `<article class="history-entry ${selected === record.id ? 'history-selected' : ''}" ${selected === record.id ? 'tabindex="-1"' : ''}>
      <div class="history-meta">${date}${location}${category ? `<span>${e(category)}</span>` : ''}</div>
      <h3>${e(record.title)}</h3><p>${e(record.description ?? record.summary)}</p>
      <div class="history-meta">${e(provenance)}${record.journalReason === 'saved' ? '<span>Pinned to journal</span>' : ''}</div>
      ${activeTab === 'milestones' && record.snapshotId ? `<div class="history-map-preview history-map-preview-inline" data-history-preview="${e(record.snapshotId)}"><span>Saved map preview</span></div>` : ''}
      ${system || links || remove ? `<div class="history-actions">${system}${links}${file}${remove}</div>` : ''}
    </article>`;
  }

  function mapGallery() {
    const form = create ? `<form data-history-milestone>
      <label>Title<input name="title" maxlength="120" required></label>
      <label>Description<textarea name="description" maxlength="1200"></textarea></label>
      <label>Saved map<select name="snapshotId">${model.snapshots.map(snapshot => option({
        id: snapshot.id, label: formatDate(snapshot.gameDate),
      }, model.latestSnapshotId)).join('')}</select></label>
      <div class="history-actions"><button class="button button-primary" type="submit">Save milestone</button>${action('cancel', 'Cancel')}</div>
    </form>` : '';
    const cards = model.snapshots.map(snapshot => `<article class="history-entry">
      <div class="history-map-preview" data-history-preview="${e(snapshot.id)}"><span>Saved map preview</span></div>
      <h3>${e(formatDate(snapshot.gameDate))}</h3>
      <p>${snapshot.systemCount} systems · ${snapshot.connectionCount} connections</p>
      ${action('map', 'View saved map', snapshot.id)}
    </article>`).join('');
    return `<section class="history-snapshots">
      <dialog data-history-delete aria-labelledby="history-delete-title"></dialog>
      <div class="history-heading"><h2>Saved galaxy maps</h2>${model.latestSnapshotId ? action('add', 'Add milestone') : ''}</div>
      ${form}
      ${map ? `<div class="history-heading">
        <h3 data-history-map-title tabindex="-1">Galaxy map · ${e(formatDate(map.snapshot.gameDate))}</h3>
        ${action('close', 'Close map')}
      </div>${renderMap(map)}` : ''}
      ${cards ? `<div class="history-snapshot-grid">${cards}</div>` : '<p>Sync to save your first galaxy map.</p>'}
    </section>`;
  }

  function filters() {
    return `<div class="history-filters">
      <label>Category<select data-history-filter="category">
        ${eventCategoryOptions(model.categories, filter.category, 'All categories')}
      </select></label>
      <label>Known system<select data-history-filter="systemId">
        ${option({ id: '', label: 'All systems' }, filter.systemId)}
        ${model.systems.map(system => option({ id: system.systemId, label: system.name }, filter.systemId)).join('')}
      </select></label>
      <label>From date<input type="date" data-history-filter="startDate" value="${e(filter.startDate || '')}"></label>
      <label>Through date<input type="date" data-history-filter="endDate" value="${e(filter.endDate || '')}"></label>
      ${action('clear', 'Clear filters', '', 'button-text')}
    </div>`;
  }

  function render() {
    if (!root) return;
    if (!model) {
      root.innerHTML = error ? `<p role="alert">${e(error)}</p>${action('reload', 'Try again')}` : '<p role="status">Loading historical records…</p>';
      return;
    }
    const visiblePage = model.pagination.tab === activeTab;
    const entries = visiblePage ? model.items : [];
    const { total, pageSize } = model.pagination;
    const lastPage = visiblePage ? Math.max(0, Math.ceil(total / pageSize) - 1) : 0;
    const focus = root.ownerDocument.activeElement?.getAttribute('data-history-filter');
    const empty = model.initialized ? 'No historical records match this view.' : 'Sync your Aurora save to import historical records.';
    const navigation = Object.entries(tabs).map(([id, text]) => (
      `<button type="button" data-history-action="tab" data-history-id="${id}" aria-pressed="${id === activeTab}">${e(text)}</button>`
    )).join('');
    const pagination = lastPage ? `<div class="history-actions">
      ${page ? action('page', 'Previous page', page - 1) : ''}
      <span>Page ${page + 1} of ${lastPage + 1}</span>
      ${page < lastPage ? action('page', 'Next page', page + 1) : ''}
    </div>` : '';
    root.innerHTML = `<section class="history-panel">
      <div class="history-tabs" role="group" aria-label="History views">${navigation}</div>
      ${feedback ? `<p role="status">${e(feedback)}</p>` : ''}
      ${error ? `<p role="alert">${e(error)}</p>` : ''}
      ${activeTab === 'milestones' ? mapGallery() : ''}
      <section class="history-records">
        <h2 data-history-heading tabindex="-1">${e(tabs[activeTab])}</h2>${filters()}
        ${entries.map(entry).join('') || `<p>${empty}</p>`}
        ${pagination}
      </section>
    </section>`;
    if (focus) root.querySelector(`[data-history-filter="${focus}"]`)?.focus({ preventScroll: true });
    observePreviews();
  }

  async function perform(call, moveFocus) {
    const version = ++epoch;
    busy = true;
    error = feedback = '';
    try {
      const applyResult = await call();
      if (version === epoch) applyResult();
    } catch (failure) {
      if (version === epoch) error = failure?.message || 'Unable to load this historical record.';
    } finally {
      if (version === epoch) {
        busy = false;
        render();
        if (!error && moveFocus) root?.querySelector(moveFocus)?.focus();
      }
    }
  }

  function load(focusEventId = null, moveFocus = null) {
    const criteria = { ...filter, pagination: { tab: activeTab, page, focusEventId } };
    return perform(async () => {
      const result = await request('history', criteria);
      return () => {
        model = result;
        page = result.pagination.page;
      };
    }, moveFocus);
  }

  function deleteMilestone(id, confirm) {
    const record = model.items.find(item => item.id === id && playerMilestone(item));
    const dialog = root.querySelector('[data-history-delete]');
    if (!record || !dialog || activeTab !== 'milestones' || create) return;
    if (!confirm) {
      dialog.dataset.milestone = id;
      dialog.innerHTML = `<header class="dialog-header"><h2 id="history-delete-title">Delete milestone?</h2></header>
        <div class="dialog-content"><p>Permanently delete “${e(record.title)}”? The saved map and all discoveries will stay in the archive.</p></div>
        <footer class="dialog-actions">
          <button type="button" class="button" data-history-action="keep" autofocus>Cancel</button>
          ${action('confirm-delete', 'Delete milestone', id, 'dossier-button dossier-delete')}
        </footer>`;
      dialog.showModal();
      return;
    }
    if (!dialog.open || dialog.dataset.milestone !== id) return;
    dialog.close();
    void perform(async () => {
      await request('deleteMilestone', { milestoneId: id, confirmDeletion: true });
      const result = await request('history', { ...filter, pagination: { tab: activeTab, page } });
      return () => {
        model = result;
        page = result.pagination.page;
        if (selected === id) selected = null;
        feedback = 'Milestone deleted.';
        onChanged?.();
      };
    }, '[data-history-heading]');
  }

  function click(event) {
    const button = event.target.closest('[data-history-action]');
    if (!button || busy) return;
    const { historyAction: name, historyId: id } = button.dataset;
    switch (name) {
      case 'tab':
        if (activeTab === id) break;
        activeTab = id;
        page = 0;
        void load(null, '[data-history-heading]');
        break;
      case 'system': onOpenSystem?.(Number(id)); break;
      case 'event': onOpenEvent?.(id); break;
      case 'file': void perform(async () => {
        const result = await request('keepHistoricalRecord', { eventId: id });
        return () => { feedback = result.alreadyFiled ? 'This event is already filed in Government Records.' : 'Event filed in Government Records.'; };
      }, '[data-history-action="file"][data-history-id="' + CSS.escape(id) + '"]'); break;
      case 'report': onOpenEventReport?.(id); break;
      case 'add': create = true; render(); root.querySelector('[name="title"]').focus(); break;
      case 'cancel': create = false; render(); break;
      case 'delete': deleteMilestone(id, false); break;
      case 'keep': root.querySelector('[data-history-delete]')?.close(); break;
      case 'confirm-delete': deleteMilestone(id, true); break;
      case 'close': map = null; render(); break;
      case 'map': void perform(async () => {
        const result = await loadSnapshot(id);
        return () => { map = result; };
      }, '[data-history-map-title]'); break;
      case 'clear': filter = {}; selected = null; page = 0; void load(); break;
      case 'reload': void load(); break;
      case 'page': page = Number(id); void load(null, '[data-history-heading]'); break;
    }
  }

  function change(event) {
    const field = event.target.dataset.historyFilter;
    if (!field) return;
    const { value } = event.target;
    if (!value) delete filter[field];
    else filter[field] = field === 'systemId' ? Number(value) : value;
    page = 0;
    selected = null;
    void load();
  }

  function submit(event) {
    if (!event.target.matches('[data-history-milestone]')) return;
    event.preventDefault();
    if (busy) return;
    const payload = Object.fromEntries(new FormData(event.target));
    void perform(async () => {
      await request('createMilestone', { ...payload, returnHistory: false });
      const result = await request('history', { ...filter, pagination: { tab: activeTab, page } });
      return () => { model = result; page = result.pagination.page; create = false; onChanged?.(); };
    });
  }

  function unmount() {
    previews?.disconnect();
    root?.removeEventListener('click', click);
    root?.removeEventListener('change', change);
    root?.removeEventListener('submit', submit);
    root = null;
    epoch++;
  }

  function mount(element, { revision: nextRevision, eventId, milestoneId } = {}) {
    const target = milestoneId || eventId;
    if (element === root && revision === nextRevision && target === selected) return;
    unmount();
    root = element;
    root.addEventListener('click', click);
    root.addEventListener('change', change);
    root.addEventListener('submit', submit);
    if (target) { activeTab = milestoneId ? 'milestones' : 'timeline'; filter = {}; page = 0; }
    selected = target;
    revision = nextRevision;
    model = null;
    map = null;
    create = false;
    busy = false;
    error = '';
    render();
    void load(target ?? null, target ? '.history-selected' : null);
  }

  return { mount, unmount };
}
