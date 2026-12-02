import { escapeText, icon } from './views.js';

const dateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const e = escapeText;

function itemCard(item, busy, archived, muted) {
  const timestamp = new Date(item.createdAt);
  const date = Number.isNaN(timestamp.getTime()) ? '' : dateFormat.format(timestamp);
  const action = (name, text, label = text) => `<button type="button" class="button button-text" data-notice-command="${name}"
    data-notice-id="${e(item.id)}" ${label !== text ? `aria-label="${e(label)}" title="${e(label)}"` : ''}
    ${busy ? 'disabled' : ''}>${e(text)}</button>`;
  return `<article class="notification-card ${item.read ? '' : 'notification-unread'}">
    <span class="notification-icon ${e(item.severity)}">${icon(item.severity === 'info' ? 'info' : 'alert', 20)}</span>
    <div class="notification-copy"><div class="notification-meta"><h2>${e(item.title)}</h2><time datetime="${e(item.createdAt)}">${e(date)}</time></div>
      <p>${e(item.message)}</p>
      <div class="notification-actions">
        ${item.action ? action('open', item.action.label || 'Open') : ''}
        ${item.read ? '' : action('read', 'Mark read')}
        ${archived ? '' : action('dismiss', 'Dismiss')}
        ${muted ? '' : action('muteType', 'Dismiss type', `Dismiss type · ${item.typeLabel}`)}
      </div>
    </div>
  </article>`;
}

export function createNotificationsView({ request, onNavigate, onChanged }) {
  let root, revision, model, error = '', view = 'current', page = 1, unreadOnly = false, busy = false, generation = 0;

  function render(openMutes = root?.querySelector('[data-notice-mutes]')?.open) {
    if (!root) return;
    const items = model?.items ?? [];
    const mutedTypes = model?.mutedTypes ?? [];
    const mutedKinds = new Set(mutedTypes.map(item => item.type));
    const archived = view === 'archived';
    let emptyMessage = error ? '' : 'Loading notifications…';
    if (model) emptyMessage = unreadOnly ? 'No unread notifications.' : archived ? 'No archived notifications.' : 'You’re caught up.';
    root.innerHTML = `<section class="notification-panel" ${busy ? 'aria-busy="true"' : ''}>
      <div class="notification-toolbar">
        <div class="notification-view-options" role="group" aria-label="Notification view">
          ${[['current', 'Current'], ['archived', 'Archived']].map(([key, label]) =>
            `<button class="button ${view === key ? 'button-primary' : ''}" type="button" data-notice-view="${key}"
              aria-pressed="${view === key}" ${busy ? 'disabled' : ''}>${label}</button>`).join('')}
        </div>
        <label class="check-line"><input type="checkbox" data-notice-unread ${unreadOnly ? 'checked' : ''} ${busy ? 'disabled' : ''}>Unread only</label>
        <button class="button" type="button" data-notice-command="markAllRead" ${!busy && model?.unreadInView ? '' : 'disabled'}>Mark all read</button>
      </div>
      ${mutedTypes.length ? `<details class="notification-mutes" data-notice-mutes ${openMutes ? 'open' : ''}>
        <summary>Muted types (${mutedTypes.length})</summary>
        <ul>${mutedTypes.map(item => `<li><span>${e(item.label)}</span>
          <button class="button button-text" type="button" data-notice-command="unmuteType" data-notice-type="${e(item.type)}"
            aria-label="Allow again · ${e(item.label)}" ${busy ? 'disabled' : ''}>Allow again</button>
        </li>`).join('')}</ul>
      </details>` : ''}
      ${error ? `<p role="alert">${e(error)}</p>${!model ? '<button type="button" class="button" data-notice-command="reload">Try again</button>' : ''}` : ''}
      ${items.length ? items.map(item => itemCard(item, busy, archived, mutedKinds.has(item.type))).join('')
        : `<p class="notification-empty" role="status">${emptyMessage}</p>`}
      ${model && (page > 1 || model.hasMore) ? `<div class="notification-pagination">
        <button class="button" type="button" data-notice-command="newer" ${busy || page <= 1 ? 'disabled' : ''}>Newer</button>
        <span>Page ${page}</span>
        <button class="button" type="button" data-notice-command="older" ${busy || !model.hasMore ? 'disabled' : ''}>Older</button>
      </div>` : ''}
    </section>`;
  }

  async function refresh(payload, target, focus) {
    const token = ++generation;
    busy = true;
    error = '';
    render();
    try {
      const options = { view, page, unreadOnly };
      const next = payload ? await request('notificationAction', { ...options, ...payload }) : await request('notifications', options);
      if (token !== generation) return;
      model = next;
      onChanged?.(next.unreadCount);
      if (page > 1 && !model.items.length) {
        --page;
        return void refresh(null, target, focus);
      }
      if (target) onNavigate?.(target);
    } catch (failure) {
      if (token === generation) error = failure?.message || 'Unable to read archive notifications.';
    } finally {
      if (token === generation) {
        busy = false;
        render(payload?.action === 'muteType' ? true : undefined);
        if (focus) (root.querySelector(focus) || root.querySelector(`[data-notice-view="${view}"]`))?.focus();
      }
    }
  }

  function click(event) {
    const selected = event.target.closest('[data-notice-view]')?.dataset.noticeView;
    if (selected && !busy && selected !== view) {
      view = selected;
      page = 1;
      unreadOnly = false;
      model = null;
      return void refresh(null, null, `[data-notice-view="${view}"]`);
    }
    const button = event.target.closest('[data-notice-command]');
    if (!button || busy) return;
    const { noticeCommand: command, noticeId: id, noticeType: type } = button.dataset;
    if (command === 'reload') return void refresh();
    if (command === 'newer' || command === 'older') {
      page += command === 'older' ? 1 : -1;
      return void refresh(null, null, `[data-notice-command="${command}"]:enabled`);
    }
    if (command === 'unmuteType') return void refresh({ action: command, type }, null, '[data-notice-mutes] summary');
    if (command === 'markAllRead') return void refresh({ action: command }, null, '[data-notice-unread]');
    const item = model?.items.find(entry => entry.id === id);
    if (!item) return;
    if (command === 'muteType') {
      return void refresh({ action: command, type: item.type }, null, '[data-notice-mutes] summary');
    }
    if (command === 'open' && item.action) {
      if (item.read) onNavigate?.(item.action);
      else void refresh({ action: 'read', id }, item.action);
      return;
    }
    if (command === 'read' || command === 'dismiss') void refresh({ action: command, id }, null, '[data-notice-unread]');
  }

  function change(event) {
    if (event.target.matches('[data-notice-unread]')) {
      unreadOnly = event.target.checked;
      page = 1;
      void refresh(null, null, '[data-notice-unread]');
    }
  }

  function unmount() {
    root?.removeEventListener('click', click);
    root?.removeEventListener('change', change);
    root = null;
    generation++;
  }

  function mount(element, { revision: nextRevision } = {}) {
    if (element === root && nextRevision === revision) return;
    unmount();
    root = element;
    revision = nextRevision;
    page = 1;
    model = null;
    root.addEventListener('click', click);
    root.addEventListener('change', change);
    render();
    void refresh();
  }

  return { mount, unmount };
}
