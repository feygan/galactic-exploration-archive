import { escapeText, icon } from './views.js';

const dateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const e = escapeText;

function itemCard(item, busy) {
  const timestamp = new Date(item.createdAt);
  const date = Number.isNaN(timestamp.getTime()) ? '' : dateFormat.format(timestamp);
  const action = (name, text) => `<button type="button" class="button button-text" data-notice-command="${name}" data-notice-id="${e(item.id)}" ${busy ? 'disabled' : ''}>${e(text)}</button>`;
  return `<article class="notification-card ${item.read ? '' : 'notification-unread'}">
    <span class="notification-icon ${e(item.severity)}">${icon(item.severity === 'info' ? 'info' : 'alert', 20)}</span>
    <div class="notification-copy"><div class="notification-meta"><h2>${e(item.title)}</h2><time datetime="${e(item.createdAt)}">${e(date)}</time></div>
      <p>${e(item.message)}</p>
      <div class="notification-actions">
        ${item.action ? action('open', item.action.label || 'Open') : ''}
        ${item.read ? '' : action('read', 'Mark read')}
        ${action('dismiss', 'Dismiss')}
      </div>
    </div>
  </article>`;
}

export function createNotificationsView({ request, onNavigate, onChanged }) {
  let root, revision, model, error = '', unreadOnly = false, busy = false, generation = 0;

  function render() {
    if (!root) return;
    const items = model?.items.filter(item => !unreadOnly || !item.read) || [];
    root.innerHTML = `<section class="notification-panel" ${busy ? 'aria-busy="true"' : ''}>
      <div class="notification-toolbar">
        <label class="check-line"><input type="checkbox" data-notice-unread ${unreadOnly ? 'checked' : ''}>Unread only</label>
        <button class="button" type="button" data-notice-command="markAllRead" ${!busy && model?.unreadCount ? '' : 'disabled'}>Mark all read</button>
      </div>
      ${error ? `<p role="alert">${e(error)}</p>${!model ? '<button type="button" class="button" data-notice-command="reload">Try again</button>' : ''}` : ''}
      ${items.length ? items.map(item => itemCard(item, busy)).join('') : `<p class="notification-empty" role="status">${model ? 'You’re caught up.' : error ? '' : 'Loading notifications…'}</p>`}
    </section>`;
  }

  async function refresh(payload, target) {
    const token = ++generation;
    busy = true;
    error = '';
    render();
    try {
      const next = payload ? await request('notificationAction', payload) : await request('notifications');
      if (token !== generation) return;
      model = next;
      if (payload) onChanged?.(next.unreadCount);
      if (target) onNavigate?.(target);
    } catch (failure) {
      if (token === generation) error = failure?.message || 'Unable to read archive notifications.';
    } finally {
      if (token === generation) {
        busy = false;
        render();
      }
    }
  }

  function click(event) {
    const button = event.target.closest('[data-notice-command]');
    if (!button || busy) return;
    const { noticeCommand: command, noticeId: id } = button.dataset;
    if (command === 'reload') return void refresh();
    if (command === 'open') {
      const item = model.items.find(entry => entry.id === id);
      if (!item?.action) return;
      if (item.read) onNavigate?.(item.action);
      else void refresh({ action: 'read', id }, item.action);
      return;
    }
    void refresh({ action: command, id });
  }

  function change(event) {
    if (event.target.matches('[data-notice-unread]')) {
      unreadOnly = event.target.checked;
      render();
      root.querySelector('[data-notice-unread]').focus();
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
    model = null;
    root.addEventListener('click', click);
    root.addEventListener('change', change);
    render();
    void refresh();
  }

  return { mount, unmount };
}
