import { escapeText, eventCategoryOptions, icon } from './views.js';

const pageSize = 15;
const count = new Intl.NumberFormat('en-GB');
const quantity = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });
const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const statusText = {
  pending: 'Needs review',
  dismissed: 'Dismissed',
  ignored: 'Type ignored',
  'filtered-unassigned': 'Hidden by event preferences',
  generated: 'Report generated',
  reported: 'Report generated',
};
const sourceLabels = {
  'race-discovery': 'Aurora discovery record',
  'save-log': 'Aurora game log',
  'discovery-date': 'Aurora discovery record',
  'aurora-discovery': 'Aurora discovery record',
  'game-log': 'Aurora game log',
  'aurora-log': 'Aurora game log',
  'observed-change': 'Archive sync comparison',
  'sync-diff': 'Archive sync comparison',
  'sync-observation': 'Archive sync comparison',
};

function displayDate(value) {
  if (!value) return 'Date unavailable';
  const day = String(value).match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  if (!day) return String(value);
  const date = new Date(day + 'T00:00:00Z');
  return Number.isNaN(date.getTime()) ? value : calendar.format(date);
}

function fallbackLabel(value) {
  const text = String(value ?? '').replace(/[-_]+/g, ' ').trim();
  return text ? text[0].toUpperCase() + text.slice(1) : '';
}

function button(label, action, iconName, attributes = '', className = '') {
  return `<button type="button" class="button ${className}" data-events-action="${action}" ${attributes}>${iconName ? icon(iconName, 17) : ''}<span>${escapeText(label)}</span></button>`;
}

function notice(message, tone = 'info') {
  return `<div class="notice notice-${tone}" role="${tone === 'error' ? 'alert' : 'status'}">${icon(tone === 'error' ? 'alert' : tone === 'success' ? 'check' : 'info', 18)}<span>${escapeText(message)}</span></div>`;
}

function eventsModel(payload) {
  const categories = Array.isArray(payload.categories) ? payload.categories : [];
  const systems = Array.isArray(payload.systems) ? payload.systems : [];
  const suggestions = Array.isArray(payload.suggestions) ? payload.suggestions : [];
  const events = Array.isArray(payload.events) ? payload.events : [];
  const records = payload.focusedEvent ? [...events, payload.focusedEvent] : events;
  return {
    initialized: payload.initialized !== false,
    categories,
    systems: [...systems].sort((left, right) => left.name.localeCompare(right.name)),
    categoryById: new Map(categories.map(item => [item.id, item])),
    suggestedIds: new Set(suggestions.map(item => item.id)),
    byId: new Map([...records, ...suggestions].map(item => [item.id, item])),
    pagination: payload.pagination ?? null,
    pendingCount: payload.pendingCount ?? suggestions.length,
    syncStamp: payload.syncStamp,
  };
}

function eventStatus(event, model) {
  if (model.suggestedIds.has(event.id)) return 'pending';
  if (event.reportCount > 0) return 'reported';
  return event.inboxStatus || 'archived';
}

function eventName(event, model) {
  return event.typeLabel || model.categoryById.get(event.kind)?.label || fallbackLabel(event.kind) || 'Event';
}

function entries(model, view) {
  const matching = [...model.byId.values()].filter(event => {
    if (view.tab === 'inbox' && !model.suggestedIds.has(event.id)) return false;
    if (view.tab === 'reviewed' && (model.suggestedIds.has(event.id) || event.inboxStatus === 'filtered-unassigned')) return false;
    const terraformingTerrain = view.category === 'terraforming' && event.kind === 'terrain' &&
      event.evidence?.terraformingRelated === true;
    return (!view.category || event.kind === view.category || event.typeId === view.category || terraformingTerrain) &&
      (!view.systemId || String(event.systemId) === view.systemId);
  });
  return matching.sort((left, right) => String(right.gameDate ?? '').localeCompare(String(left.gameDate ?? '')) ||
    ((right.sourceTime ?? 0) - (left.sourceTime ?? 0)) ||
    String(left.title ?? '').localeCompare(String(right.title ?? '')) ||
    String(left.id).localeCompare(String(right.id)));
}

function options(list, current, placeholder) {
  return `<option value="">${placeholder}</option>${list.map(item => `<option value="${escapeText(item.id)}" ${String(item.id) === current ? 'selected' : ''}>${escapeText(item.label || item.name)}</option>`).join('')}`;
}

function eventPill(event, model) {
  const status = eventStatus(event, model);
  return `<span class="event-status ${status === 'pending' ? 'event-status-new' : status === 'reported' || status === 'generated' ? 'event-status-report' : ''}">${escapeText(statusText[status] || 'In archive')}</span>`;
}

function eventNote(event, view) {
  const note = view.notes.get(event.id);
  if (!note || note.loading) return '<p class="event-note-status" role="status">Loading note.</p>';
  if (!note.loaded) {
    return `<p class="event-note-status" role="alert">${escapeText(note.error)}</p>
      ${button('Retry note', 'reload-note', 'refresh')}`;
  }
  const disabled = note.saving || view.busy ? 'disabled' : '';
  const feedback = note.error || note.status || '';
  return `<form data-events-note-form>
      <label class="form-field"><span>Personal event note</span>
        <textarea name="note" rows="4" maxlength="4000" placeholder="Add a note" ${disabled}>${escapeText(note.draft)}</textarea>
      </label>
      <div class="event-note-actions">
        <button type="submit" class="button" ${disabled}>${icon('check', 16)} Save note</button>
        ${note.text ? button('Delete note', 'delete-note', 'close', disabled, 'button-text') : ''}
        <span class="event-note-status" role="${note.error ? 'alert' : 'status'}">${escapeText(feedback)}</span>
      </div>
    </form>`;
}

function colonyEvidence(evidence) {
  const profile = evidence?.colonyProfile;
  if (!profile) return '';
  const facilities = Array.isArray(profile.facilities) ? profile.facilities.filter(item => item.name) : [];
  const population = Number.isFinite(evidence.populationMillions)
    ? quantity.format(evidence.populationMillions * 1_000_000) : null;
  return `<section class="event-colony event-summary" aria-label="Colony evidence">
    <h4>Colony at observation</h4>
    <dl class="event-facts">
      ${evidence.colonyName ? `<div><dt>Colony</dt><dd>${escapeText(evidence.colonyName)}</dd></div>` : ''}
      ${profile.label ? `<div><dt>Recorded profile</dt><dd>${escapeText(profile.label)}</dd></div>` : ''}
      ${population != null ? `<div><dt>Residents</dt><dd>${population}</dd></div>` : ''}
    </dl>
    ${facilities.length ? `<details><summary>Recorded facilities</summary>
      <ul class="event-facility-list">${facilities.map(facility => `<li><span>${escapeText(facility.name)}</span>${Number.isFinite(facility.amount) ? `<strong>${quantity.format(facility.amount)}</strong>` : ''}</li>`).join('')}</ul>
    </details>` : ''}
  </section>`;
}

function reportEvidence(evidence) {
  const details = evidence?.recordDetails ?? [];
  const chronology = evidence?.relatedRecords ?? [];
  const snapshot = evidence?.currentContext;
  if (!details.length && !chronology.length && !snapshot?.facts?.length) return '';
  const facts = items => `<dl class="event-facts">${items.map(({ label, value }) =>
    `<div><dt>${escapeText(label)}</dt><dd>${escapeText(value)}</dd></div>`).join('')}</dl>`;
  return `<details class="event-summary event-report-evidence">
    <summary>Evidence for reports</summary>
    ${details.length ? facts(details) : ''}
    ${chronology.length ? `<h4>Related entries</h4>${chronology.map(item => `<p><strong>${escapeText(item.gameDate)} · ${escapeText(item.title)}</strong><br>${escapeText(item.summary)}</p>`).join('')}` : ''}
    ${snapshot?.facts?.length ? `<h4>Archive context · ${escapeText(snapshot.gameDate)}</h4>${facts(snapshot.facts)}` : ''}
  </details>`;
}

function dismissLabel(selected) {
  return selected ? `Dismiss selected (${count.format(selected)})` : 'Dismiss selected';
}

function checked(eventId, view) {
  return view.allSelected ? !view.uncheckedIds.has(eventId) : view.checkedIds.has(eventId);
}

function selectedCount(model, view) {
  return view.allSelected && model.pagination ? Math.max(0, model.pagination.total - view.uncheckedIds.size) : view.checkedIds.size;
}

function listPanel(model, view) {
  const items = entries(model, view);
  const total = model.pagination?.total ?? items.length;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  view.page = Math.min(view.page, pageCount - 1);
  const start = view.page * pageSize;
  const visible = model.pagination ? items : items.slice(start, start + pageSize);
  const filtered = Boolean(view.category || view.systemId);
  if (!items.length) {
    if (!model.initialized) {
      return `<div class="events-empty-list">${icon('refresh', 25)}<h3>Event history awaits a sync</h3><p>Sync your Aurora save to import the discovery dates and event log entries it retains.</p></div>`;
    }
    const title = filtered ? 'No matching events' : view.tab === 'inbox' ? 'Inbox clear' : 'No reviewed events';
    const message = filtered ? 'Try a different type or system.' : view.tab === 'inbox'
      ? 'New qualifying events appear after a manual sync.'
      : 'Dismissed and reported suggestions appear here.';
    return `<div class="events-empty-list">${icon(view.tab === 'inbox' ? 'check' : 'history', 25)}<h3>${title}</h3><p>${message}</p></div>`;
  }
  const inbox = view.tab === 'inbox';
  const disabled = view.busy ? 'disabled' : '';
  const selected = selectedCount(model, view);
  const bulk = inbox ? `<div class="events-bulk">
    <label class="events-check-all"><input type="checkbox" data-events-check-all="${total}" ${disabled}>
      <span>${filtered ? 'Select all matching events' : 'Select all in Inbox'}</span></label>
    ${button(dismissLabel(selected), 'dismiss-selected', 'close', !selected || view.busy ? 'disabled' : '')}
  </div>` : '';
  return `${bulk}<ul class="event-rows${inbox ? ' event-rows-inbox' : ''}" aria-label="${inbox ? 'Event suggestions' : 'Reviewed events'}">
    ${visible.map(event => `<li>${inbox ? `<label class="event-select"><input type="checkbox" data-events-check-id="${escapeText(event.id)}"
      aria-label="Select ${escapeText(event.title || eventName(event, model))}" ${checked(event.id, view) ? 'checked' : ''} ${disabled}></label>` : ''}
    <button type="button" class="event-row" aria-pressed="${event.id === view.eventId}" data-events-action="select" data-event-id="${escapeText(event.id)}">
      <span class="event-row-icon">${icon(event.kind === 'discovery' ? 'stars' : event.kind === 'research' ? 'reports' : 'events', 17)}</span>
      <span class="event-row-copy"><strong>${escapeText(event.title || eventName(event, model))}</strong>
        <span>${escapeText(event.summary || [eventName(event, model), event.systemName].filter(Boolean).join(' · '))}</span></span>
      <span class="event-row-end"><time>${escapeText(displayDate(event.gameDate))}</time>${icon('chevron', 15)}</span>
    </button></li>`).join('')}
  </ul>
  <div class="events-paging"><span role="status">${count.format(start + 1)}–${count.format(start + visible.length)} of ${count.format(total)}</span>
    ${pageCount > 1 ? `<div>${button('Previous', 'page-prev', 'back', view.page === 0 ? 'disabled' : '')}${button('Next', 'page-next', 'arrow', view.page === pageCount - 1 ? 'disabled' : '')}</div>` : ''}
  </div>`;
}

function detailPanel(model, view, callbacks) {
  const event = model.byId.get(view.eventId);
  if (!event) return `<div class="events-empty-detail">
    <span class="event-detail-icon">${icon('events', 25)}</span><h3 id="events-detail-title">Event details</h3><p>Select an event to view its source and report options.</p>
  </div>`;
  const category = model.categoryById.get(event.typeId) ?? model.categoryById.get(event.kind);
  const status = eventStatus(event, model);
  const disable = view.busy ? 'disabled' : '';
  const source = sourceLabels[event.provenance] ?? (fallbackLabel(event.provenance) || 'Archive event record');
  const dateTitle = ['observed-change', 'sync-diff', 'sync-observation'].includes(event.provenance) ? 'In-game observation date' : 'Aurora date';
  return `<div class="events-detail-head">
    <span class="event-detail-icon">${icon('events', 21)}</span>
    <div><span class="event-detail-type">${escapeText(eventName(event, model))}</span><h3 id="events-detail-title">${escapeText(event.title || eventName(event, model))}</h3></div>
    ${eventPill(event, model)}
  </div>
  <dl class="event-facts">
    <div><dt>${dateTitle}</dt><dd>${escapeText(displayDate(event.gameDate))}</dd></div>
    <div><dt>Source</dt><dd>${escapeText(source)}</dd></div>
    ${event.systemName ? `<div><dt>System</dt><dd>${escapeText(event.systemName)}</dd></div>` : ''}
    ${event.evidence?.bodyName ? `<div><dt>Body</dt><dd>${escapeText(event.evidence.bodyName)}</dd></div>` : ''}
  </dl>
  ${event.summary ? `<section class="event-summary" aria-label="Recorded facts"><h4>Recorded facts</h4><p>${escapeText(event.summary)}</p></section>` : ''}
  ${colonyEvidence(event.evidence)}
  ${reportEvidence(event.evidence)}
  <div class="event-links">
    ${event.systemId != null && callbacks.onOpenSystem ? button(event.bodyId != null ? 'Open body' : 'Open system', 'system', 'map') : ''}
    ${callbacks.onOpenHistory ? button('View historical record', 'history', 'history') : ''}
    ${callbacks.onOpenArtwork ? button('Event artwork', 'artwork', 'stars') : ''}
  </div>
  ${view.confirmIgnore ? `<div class="event-confirm" role="group" aria-label="Confirm event type preference">
    <strong>Ignore ${escapeText(eventName(event, model))} suggestions?</strong>
    <p>This applies to the entire event type. Re-enable it in Event preferences.</p>
    <div>${button('Cancel', 'cancel-ignore', '', disable)}${button('Ignore event type', 'apply-ignore', 'check', disable, 'button-primary')}</div>
  </div>` : ''}
  <div class="event-actions">
    ${callbacks.onOpenEventReport ? button(event.reportCount > 0 ? 'Open reports' : 'Generate report', 'report', 'reports', disable, 'button-primary') : ''}
    ${status === 'pending' ? button('Dismiss', 'dismiss', 'close', disable) : ''}
    ${status === 'dismissed' && !category?.ignored ? button('Restore to inbox', 'restore', 'refresh', disable) : ''}
    ${status === 'pending' && category && !category.ignored && !view.confirmIgnore ? button('Ignore event type', 'confirm-ignore', 'sliders', disable, 'button-text') : ''}
    ${button('File in Government Records', 'file-event', 'government-records', disable)}
    ${button(event.journal ? 'Remove journal pin' : 'Pin to journal', 'journal', 'history', disable, 'button-text')}
  </div>
  <section class="event-note" data-events-region="note" aria-label="Personal event note">${eventNote(event, view)}</section>`;
}

function inbox(model, view, callbacks) {
  return `<section class="events-inbox" aria-labelledby="events-inbox-title">
    <header class="events-inbox-header"><div><h2 id="events-inbox-title">Event Inbox</h2><p>Review events detected during manual synchronisation.</p></div>
      ${callbacks.onOpenEventSettings ? button('Event preferences', 'preferences', 'sliders') : ''}
    </header>
    <div data-events-region="feedback">${view.feedback ? notice(view.feedback.message, view.feedback.tone) : ''}</div>
    <div class="events-controls">
      <div class="events-tabs" role="group" aria-label="Inbox status">
        <button type="button" data-events-action="tab" data-events-tab="inbox" aria-pressed="${view.tab === 'inbox'}">Inbox <span>${count.format(model.pendingCount)}</span></button>
        <button type="button" data-events-action="tab" data-events-tab="reviewed" aria-pressed="${view.tab === 'reviewed'}">Reviewed</button>
      </div>
      <div class="events-filters">
        <label class="form-field"><span>Event type</span><select data-events-filter="category">${eventCategoryOptions(model.categories, view.category, 'All types')}</select></label>
        <label class="form-field"><span>System</span><select data-events-filter="systemId">${options(model.systems, view.systemId, 'All systems')}</select></label>
      </div>
    </div>
    <div class="events-layout">
      <section class="widget events-list" aria-label="Events list" data-events-region="list">${listPanel(model, view)}</section>
      <section class="widget events-detail" aria-labelledby="events-detail-title" aria-live="polite" tabindex="-1" data-events-region="detail">${detailPanel(model, view, callbacks)}</section>
    </div>
  </section>`;
}

export function createEventsView({ request, onOpenSystem, onOpenEventReport, onOpenHistory, onOpenEventSettings, onOpenArtwork, onChanged }) {
  const callbacks = { onOpenSystem, onOpenEventReport, onOpenHistory, onOpenEventSettings, onOpenArtwork };
  const view = { tab: 'inbox', category: '', systemId: '', page: 0, eventId: null, busy: false,
    confirmIgnore: false, feedback: null, notes: new Map(), checkedIds: new Set(),
    allSelected: false, uncheckedIds: new Set(), selectionSyncStamp: null };
  let container;
  let listeners;
  let model;
  let sequence = 0;
  let noteFocusId = null;

  function unmount() {
    sequence += 1;
    listeners?.abort();
    container = null;
    model = null;
    noteFocusId = null;
  }

  function region(name) {
    return container?.querySelector('[data-events-region="' + name + '"]');
  }

  function render() {
    container.innerHTML = inbox(model, view, callbacks);
    updateBulkControls();
    void loadNote();
  }

  function showPanels() {
    region('list').innerHTML = listPanel(model, view);
    region('detail').innerHTML = detailPanel(model, view, callbacks);
    updateBulkControls();
    void loadNote();
  }

  function updateBulkControls() {
    const list = region('list');
    const all = list?.querySelector('[data-events-check-all]');
    if (!all) return;
    const selected = selectedCount(model, view);
    all.checked = selected === Number(all.dataset.eventsCheckAll);
    all.indeterminate = selected > 0 && !all.checked;
    const dismiss = list.querySelector('[data-events-action="dismiss-selected"]');
    dismiss.disabled = !selected || view.busy;
    dismiss.querySelector('span').textContent = dismissLabel(selected);
  }

  function changeChecks(control) {
    if (control.hasAttribute('data-events-check-all')) {
      clearSelection();
      if (control.checked && model.pagination) {
        view.allSelected = true;
        view.selectionSyncStamp = model.syncStamp;
      } else if (control.checked) {
        view.checkedIds = new Set(entries(model, view).map(event => event.id));
      }
      for (const row of region('list').querySelectorAll('[data-events-check-id]')) row.checked = control.checked;
    } else if (view.allSelected) {
      if (control.checked) view.uncheckedIds.delete(control.dataset.eventsCheckId);
      else view.uncheckedIds.add(control.dataset.eventsCheckId);
    } else if (control.checked) view.checkedIds.add(control.dataset.eventsCheckId);
    else view.checkedIds.delete(control.dataset.eventsCheckId);
    updateBulkControls();
  }

  function showFeedback() {
    region('feedback').innerHTML = view.feedback ? notice(view.feedback.message, view.feedback.tone) : '';
  }

  function select(id, focusDetail = false) {
    if (!model.byId.has(id)) return;
    if (noteFocusId !== id) noteFocusId = null;
    view.eventId = id;
    view.confirmIgnore = false;
    view.feedback = null;
    for (const control of region('list').querySelectorAll('[data-event-id]')) {
      control.setAttribute('aria-pressed', String(control.dataset.eventId === id));
    }
    region('detail').innerHTML = detailPanel(model, view, callbacks);
    showFeedback();
    void loadNote();
    if (focusDetail || container.clientWidth < 740) region('detail').focus();
  }

  function pickFirst() {
    const matches = entries(model, view);
    if (!model.pagination) view.page = Math.min(view.page, Math.max(0, Math.ceil(matches.length / pageSize) - 1));
    view.eventId = matches[model.pagination ? 0 : view.page * pageSize]?.id ?? null;
    view.confirmIgnore = false;
  }

  function clearSelection() {
    view.checkedIds.clear();
    view.uncheckedIds.clear();
    view.allSelected = false;
    view.selectionSyncStamp = null;
  }

  function listFilters() {
    return {
      ...(view.category ? { category: view.category } : {}),
      ...(view.systemId ? { systemId: Number(view.systemId) } : {}),
    };
  }

  function pageRequest(focusEventId) {
    return { ...listFilters(), pagination: { page: view.page, tab: view.tab, focusEventId } };
  }

  function applyModel(payload) {
    model = eventsModel(payload);
    if (model.pagination) {
      view.page = model.pagination.page;
      view.tab = model.pagination.tab;
    }
  }

  async function reloadPage(focusSelector, restore = {}) {
    const activeSequence = sequence;
    const previous = model?.pagination;
    view.busy = true;
    for (const control of container.querySelectorAll('button, select, input')) control.disabled = true;
    try {
      const updated = await request('events', pageRequest());
      if (sequence !== activeSequence) return;
      applyModel(updated);
      pickFirst();
    } catch (error) {
      if (sequence !== activeSequence) return;
      if (previous) {
        view.page = previous.page;
        view.tab = previous.tab;
      }
      Object.assign(view, restore);
      view.feedback = { message: error?.message || 'Unable to load the event page.', tone: 'error' };
    } finally {
      if (sequence === activeSequence) {
        view.busy = false;
        render();
        const target = container.querySelector(focusSelector) ?? region('list').querySelector('.events-paging button:not(:disabled)');
        target?.focus({ preventScroll: true });
      }
    }
  }

  function drawNote() {
    const event = model?.byId.get(view.eventId);
    const panel = region('note');
    if (!panel || !event) return;
    panel.innerHTML = eventNote(event, view);
    if (noteFocusId === event.id) {
      const input = panel.querySelector('textarea');
      if (input) {
        noteFocusId = null;
        input.focus();
      }
    }
  }

  async function loadNote(retry = false) {
    const eventId = view.eventId;
    if (!model?.byId.has(eventId)) return;
    if (!retry && view.notes.has(eventId)) return;
    const activeSequence = sequence;
    view.notes.set(eventId, { loading: true });
    drawNote();
    try {
      const result = await request('eventNote', { eventId });
      if (activeSequence !== sequence) return;
      const text = result.text || '';
      view.notes.set(eventId, { loaded: true, text, draft: text });
    } catch (error) {
      if (activeSequence !== sequence) return;
      view.notes.set(eventId, { error: error?.message || 'Unable to load the event note.' });
    }
    if (activeSequence === sequence && eventId === view.eventId) drawNote();
  }

  async function saveNote(remove = false) {
    const eventId = view.eventId;
    const note = view.notes.get(eventId);
    if (!note?.loaded || note.saving || view.busy) return;
    const activeSequence = sequence;
    const text = remove ? '' : note.draft.trim();
    Object.assign(note, { saving: true, status: 'Saving note.', error: '' });
    drawNote();
    try {
      const result = await request('eventNote', { eventId, text });
      if (activeSequence !== sequence) return;
      Object.assign(note, { text: result.text, draft: result.text, status: result.text ? 'Note saved.' : 'Note deleted.' });
    } catch (error) {
      if (activeSequence !== sequence) return;
      note.error = error?.message || 'Unable to save the event note.';
    } finally {
      note.saving = false;
      if (activeSequence === sequence && eventId === view.eventId) {
        drawNote();
        region('note')?.querySelector('textarea')?.focus({ preventScroll: true });
      }
    }
  }

  async function fileEvent(eventId) {
    const activeSequence = sequence;
    view.busy = true;
    showPanels();
    try {
      const { alreadyFiled } = await request('keepHistoricalRecord', { eventId });
      if (sequence !== activeSequence) return;
      view.feedback = { message: alreadyFiled ? 'This event is already filed in Government Records.' : 'Event filed in Government Records.', tone: 'success' };
    } catch (error) {
      if (sequence === activeSequence) view.feedback = { message: error.message || 'Unable to file this event.', tone: 'error' };
    } finally {
      if (sequence === activeSequence) {
        view.busy = false;
        render();
        container.querySelector('[data-events-action="file-event"]')?.focus({ preventScroll: true });
      }
    }
  }

  async function updateEvents(operation, payload, successMessage, bulk = false) {
    if (view.busy) return;
    const activeSequence = sequence;
    view.busy = true;
    showPanels();
    for (const filter of container.querySelectorAll('[data-events-filter]')) filter.disabled = true;
    try {
      let dismissedCount = 0;
      let updated;
      const ids = payload.eventIds;
      if (model.pagination && ids?.length > 500) {
        for (let index = 0; index < ids.length; index += 500) {
          updated = await request(operation, { ...pageRequest(), eventIds: ids.slice(index, index + 500) });
          dismissedCount += updated.dismissedCount;
          if (sequence !== activeSequence) return;
        }
        updated = { ...updated, dismissedCount };
      } else {
        updated = await request(operation, model.pagination ? { ...pageRequest(), ...payload } : payload);
      }
      if (sequence !== activeSequence) return;
      applyModel(updated);
      view.feedback = { message: successMessage(updated), tone: 'success' };
      view.confirmIgnore = false;
      if (bulk) clearSelection();
      else if (model.pagination) {
        if (payload.eventId && !model.suggestedIds.has(payload.eventId)) view.checkedIds.delete(payload.eventId);
      } else for (const id of view.checkedIds) {
        if (!model.suggestedIds.has(id)) view.checkedIds.delete(id);
      }
      const index = entries(model, view).findIndex(event => event.id === view.eventId);
      if (index < 0) pickFirst();
      else if (bulk && !model.pagination) view.page = Math.floor(index / pageSize);
      onChanged?.();
    } catch (error) {
      if (sequence !== activeSequence) return;
      view.feedback = { message: error?.message || 'The event action could not be completed.', tone: 'error' };
    } finally {
      if (sequence === activeSequence) {
        view.busy = false;
        render();
        const list = region('list');
        const focus = bulk ? (list.querySelector('[data-events-action="dismiss-selected"]:not(:disabled)')
          ?? list.querySelector('[data-events-check-all]') ?? container.querySelector('[data-events-tab="inbox"]')) : region('detail');
        focus?.focus({ preventScroll: true });
      }
    }
  }

  function eventAction(action, message) {
    if (view.eventId) void updateEvents('eventAction', { eventId: view.eventId, action }, () => message);
  }

  function dismissSelected() {
    if (view.tab !== 'inbox' || !selectedCount(model, view)) return;
    const selection = view.allSelected
      ? { selection: { ...listFilters(), syncStamp: view.selectionSyncStamp, exceptEventIds: [...view.uncheckedIds] } }
      : { eventIds: [...view.checkedIds] };
    void updateEvents('dismissEvents', selection, ({ dismissedCount }) => {
      if (!dismissedCount) return 'The selected events are already out of the inbox.';
      return dismissedCount === 1 ? '1 event dismissed.' : `${count.format(dismissedCount)} events dismissed.`;
    }, true);
  }

  function chooseTab(tab) {
    if (tab === view.tab) return;
    view.tab = tab;
    view.page = 0;
    view.feedback = null;
    clearSelection();
    if (model.pagination) {
      void reloadPage('[data-events-tab="' + tab + '"]');
      return;
    }
    pickFirst();
    render();
    container.querySelector('[data-events-tab="' + tab + '"]')?.focus();
  }

  function movePage(control) {
    const action = control.dataset.eventsAction;
    view.page += action === 'page-next' ? 1 : -1;
    if (model.pagination) {
      void reloadPage('[data-events-action="' + action + '"]:not(:disabled)');
      return;
    }
    pickFirst();
    showPanels();
    const list = region('list');
    const sameButton = list.querySelector('[data-events-action="' + action + '"]:not(:disabled)');
    (sameButton ?? list.querySelector('.events-paging button:not(:disabled)'))?.focus();
  }

  function toggleConfirmation(value) {
    view.confirmIgnore = value;
    const panel = region('detail');
    panel.innerHTML = detailPanel(model, view, callbacks);
    panel.querySelector(value ? '[data-events-action="cancel-ignore"]' : '[data-events-action="confirm-ignore"]')?.focus();
  }

  function activate(event) {
    const control = event.target.closest('[data-events-action]');
    if (!control || control.disabled || view.busy) return;
    if (control.dataset.eventsAction === 'retry' && !model) {
      void mount(container);
      return;
    }
    if (!model) return;
    const selected = model.byId.get(view.eventId);
    switch (control.dataset.eventsAction) {
      case 'preferences':
        onOpenEventSettings?.();
        break;
      case 'tab':
        chooseTab(control.dataset.eventsTab);
        break;
      case 'select':
        select(control.dataset.eventId);
        break;
      case 'page-prev':
      case 'page-next':
        movePage(control);
        break;
      case 'system':
        if (selected?.systemId != null) onOpenSystem?.(selected.systemId, selected.bodyId ?? null);
        break;
      case 'history':
        if (selected) onOpenHistory?.(selected.id);
        break;
      case 'report':
        if (selected) onOpenEventReport?.(selected.id);
        break;
      case 'artwork':
        if (selected) onOpenArtwork?.('event', selected.id);
        break;
      case 'reload-note':
        void loadNote(true);
        break;
      case 'delete-note':
        void saveNote(true);
        break;
      case 'dismiss':
        if (selected) eventAction('dismiss', 'Suggestion dismissed.');
        break;
      case 'dismiss-selected':
        dismissSelected();
        break;
      case 'restore':
        if (selected) eventAction('restore', 'Suggestion restored to the inbox.');
        break;
      case 'file-event':
        if (selected) void fileEvent(selected.id);
        break;
      case 'journal':
        if (selected) eventAction(selected.journal ? 'removeFromJournal' : 'saveToJournal', selected.journal ? 'Journal pin removed.' : 'Pinned to the journal.');
        break;
      case 'confirm-ignore':
        toggleConfirmation(true);
        break;
      case 'cancel-ignore':
        toggleConfirmation(false);
        break;
      case 'apply-ignore':
        if (selected) eventAction('ignoreCategory', 'Suggestions for this event type are ignored.');
        break;
    }
  }

  function bind() {
    const signal = listeners.signal;
    container.addEventListener('click', activate, { signal });
    container.addEventListener('input', event => {
      if (!event.target.form?.hasAttribute('data-events-note-form')) return;
      const note = view.notes.get(view.eventId);
      if (note?.loaded && !note.saving) note.draft = event.target.value;
    }, { signal });
    container.addEventListener('submit', event => {
      if (!event.target.hasAttribute('data-events-note-form')) return;
      event.preventDefault();
      void saveNote();
    }, { signal });
    container.addEventListener('change', event => {
      if (!model || view.busy) return;
      if (event.target.matches('[data-events-check-all], [data-events-check-id]')) {
        changeChecks(event.target);
        return;
      }
      const filter = event.target.dataset.eventsFilter;
      if (!['category', 'systemId'].includes(filter)) return;
      const previous = view[filter];
      view[filter] = event.target.value;
      view.page = 0;
      view.feedback = null;
      clearSelection();
      if (model.pagination) {
        void reloadPage('[data-events-filter="' + filter + '"]', { [filter]: previous });
        return;
      }
      pickFirst();
      showPanels();
      showFeedback();
    }, { signal });
    container.addEventListener('keydown', event => {
      if (event.key !== 'Escape' || !view.confirmIgnore || view.busy) return;
      event.preventDefault();
      toggleConfirmation(false);
    }, { signal });
  }

  async function mount(target, { eventId = null, focusNote = false } = {}) {
    const previous = view.eventId;
    unmount();
    if (!target) return;
    container = target;
    noteFocusId = focusNote ? eventId : null;
    listeners = new AbortController();
    bind();
    const activeSequence = sequence;
    view.busy = false;
    view.confirmIgnore = false;
    view.feedback = null;
    view.notes = new Map();
    clearSelection();
    if (eventId != null) {
      view.category = '';
      view.systemId = '';
      view.page = 0;
    }
    container.innerHTML = notice('Loading event suggestions.');
    try {
      const payload = await request('events', pageRequest(eventId));
      if (sequence !== activeSequence) return;
      applyModel(payload);
      if (eventId != null && model.byId.has(eventId)) {
        view.category = '';
        view.systemId = '';
        view.eventId = eventId;
        view.tab = model.suggestedIds.has(eventId) ? 'inbox' : 'reviewed';
        if (!model.pagination) view.page = Math.max(0, Math.floor(entries(model, view).findIndex(item => item.id === eventId) / pageSize));
      } else if (!model.byId.has(previous) || !entries(model, view).some(item => item.id === previous)) {
        pickFirst();
      }
      if (eventId != null && !model.byId.has(eventId)) view.feedback = { message: 'This event is unavailable in the current archive.', tone: 'info' };
      render();
      if (!focusNote && eventId != null && model.byId.has(eventId)) region('detail')?.focus({ preventScroll: true });
    } catch (error) {
      if (sequence !== activeSequence) return;
      container.innerHTML = notice(error?.message || 'Unable to load the Event Inbox.', 'error') + button('Try again', 'retry', 'refresh');
    }
  }

  return { mount, unmount };
}
