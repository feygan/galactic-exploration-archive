const iconPaths = {
  xenology: '<path d="M12 2c5.5 0 9 3.6 9 8 0 4.8-5.6 12-9 12S3 14.8 3 10c0-4.4 3.5-8 9-8Z"/><path d="M6.5 10c2 .1 3.7 1.5 4 4-2.2 0-3.7-1.9-4-4Zm11 0c-2 .1-3.7 1.5-4 4 2.2 0 3.7-1.9 4-4ZM11 18h2"/>',
  trash: '<path d="M4 7h16m-14 0 1 13h10l1-13M9 7V4h6v3m-5 3v7m4-7v7"/>',
  archive: '<circle cx="12" cy="12" r="3"/><ellipse cx="12" cy="12" rx="10" ry="5" transform="rotate(-44 12 12)"/>',
  dashboard: '<rect x="3.5" y="3.5" width="7" height="7" rx="1"/><rect x="13.5" y="3.5" width="7" height="7" rx="1"/><rect x="3.5" y="13.5" width="7" height="7" rx="1"/><rect x="13.5" y="13.5" width="7" height="7" rx="1"/>',
  cartography: '<circle cx="12" cy="12" r="8.5"/><path d="m15.8 8.2-2 5.6-5.6 2 2-5.6 5.6-2ZM12 1.5v2m0 17v2M1.5 12h2m17 0h2"/>',
  'government-records': '<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v12h14V8m-9 4h4"/>',
  government: '<path d="m3 8 9-5 9 5H3Zm1 12h16M5 16.5h14M7 11v5.5m5-5.5v5.5m5-5.5v5.5"/>',
  science: '<path d="M8 2.5h8M9.5 3v6L3 19a1.6 1.6 0 0 0 1.5 2.5h15A1.6 1.6 0 0 0 21 19L14.5 9V3M7 13c3-2 7 2 10 0"/><circle cx="11" cy="17.2" r="1.1"/>',
  archaeology: '<path d="M2 21h20M4 20v-9l4-3v12m3 0V4l6-2v8l3 2v8m-6 0v-6h3v6M14 7v2"/>',
  xenotechnology: '<path d="m12 2 9 6v8l-9 6-9-6V8zM3 8l9 5 9-5m-9 5v9m0-20v6m-9 8 5-2.8M21 16l-5-2.8"/>',
  biosphere: '<path d="M4 21C5 13 15 13 18 6M6 16C1 6 14 6 21 2c0 9-3 18-13 16"/>',
  map: '<path d="m6 7 6 9m0 0 6-8M6 7l12 1"/><circle cx="5.5" cy="6.5" r="2.5"/><circle cx="12" cy="17.5" r="2.5"/><circle cx="18.5" cy="7.5" r="2.5"/>',
  system: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 1.5v2.5m0 16v2.5M1.5 12H4m16 0h2.5"/>',
  sectors: '<path d="M12 2.5 21 7.7v8.6l-9 5.2-9-5.2V7.7l9-5.2Zm0 5v9m-3.9-6.8 7.8 4.6m0-4.6-7.8 4.6"/>',
  naval: '<path d="M12 3v12m-3-9h6M4 12c0 5 3 8 8 9 5-1 8-4 8-9m-16 0 3 3m13-3-3 3"/><circle cx="12" cy="3" r="1.5"/>',
  fleet: '<path d="m12 3 8 14-8-3-8 3 8-14Zm0 11v7M8 20l4 1 4-1"/>',
  commanders: '<circle cx="12" cy="7" r="3.5"/><path d="M4.5 21v-2a7.5 7.5 0 0 1 15 0v2m-10-1 2.5-2 2.5 2"/>',
  events: '<path d="M3 12h4l2.5-6 5 12 2.5-6H21"/>',
  history: '<path d="M3.5 4.5h17v15h-17zM3.5 9h17M8 2.5v4m8-4v4M8 13h2m4 0h2m-8 3h2m4 0h2"/>',
  search: '<circle cx="10.5" cy="10.5" r="5.5"/><path d="m15 15 4.5 4.5"/>',
  notifications: '<path d="M18 9a6 6 0 0 0-12 0c0 6-2 7-2 7h16s-2-1-2-7m-8 10a2 2 0 0 0 4 0"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3m0 13v3m-9.5-9.5h3m13 0h3M5.3 5.3l2.1 2.1m9.2 9.2 2.1 2.1m0-13.4-2.1 2.1m-9.2 9.2-2.1 2.1"/><circle cx="12" cy="12" r="7"/>',
  refresh: '<path d="M19.5 8.5A8 8 0 0 0 6 5.5L3.5 8m0 0V3.5m0 4.5H8m-3.5 7.5A8 8 0 0 0 18 18.5l2.5-2.5m0 0h-4.5m4.5 0v4.5"/>',
  sliders: '<path d="M4 6h5m4 0h7M4 12h8m4 0h4M4 18h2m4 0h10"/><circle cx="11" cy="6" r="2"/><circle cx="14" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
  stars: '<path d="m11 2 2.3 6.7L20 11l-6.7 2.3L11 20l-2.3-6.7L2 11l6.7-2.3L11 2Zm7 14v5m-2.5-2.5h5m-.5-15v4m-2-2h4"/>',
  planet: '<circle cx="12" cy="12" r="6.5"/><path d="M6.3 9C3 10.6 1.2 12.6 2 14.1c1 2 6.1 1.6 11.5-.9s8.9-6.1 7.9-8.1c-.6-1.1-2.4-1.4-4.8-1"/>',
  moon: '<path d="M20.5 14.3A9 9 0 0 1 9.7 3.5a8.8 8.8 0 1 0 10.8 10.8Z"/>',
  connection: '<circle cx="5" cy="12" r="2.5"/><circle cx="19" cy="12" r="2.5"/><path d="M7.5 12h9m-5-3 3 3-3 3"/>',
  colonies: '<path d="M3.5 20.5h17m-15 0V10l6.5-5 6.5 5v10m-9 0v-5h5v5M18.5 7V4"/>',
  terraforming: '<path d="M4 16h16M6 12c3-2.5 9-2.5 12 0M9 8c1.7-1.2 4.3-1.2 6 0M12 3v2"/><path d="M6 20a9 9 0 0 1-3-7m15 7a9 9 0 0 0 3-7"/>',
  followups: '<path d="M4 7h16v13H4zM3 7l2-4h14l2 4m-13.5 6L11 16l5-6"/>',
  reports: '<path d="M6 3.5h8l4 4v13H6zm7.5 0V8H18m-9 4h6m-6 4h6"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="8.5" cy="9.25" r="1.5"/><path d="m4 16 4-3.5 4 3 4-5 4 4"/>',
  billing: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 9h18m-14 6h4"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  back: '<path d="M20 12H4m6-6-6 6 6 6"/>',
  up: '<path d="m6 14 6-6 6 6"/>',
  down: '<path d="m6 10 6 6 6-6"/>',
  reorder: '<path d="M4 6h8m-8 6h8m-8 6h8m5-14v16m-3-13 3-3 3 3m-6 10 3 3 3-3"/>',
  grip: '<path d="M9 5h.01M15 5h.01M9 12h.01M15 12h.01M9 19h.01M15 19h.01" stroke-width="3"/>',
  check: '<path d="m5 12 5 5L19 7"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  database: '<ellipse cx="12" cy="5.8" rx="7.5" ry="3.2"/><path d="M4.5 5.8v12.4c0 1.8 3.4 3.3 7.5 3.3s7.5-1.5 7.5-3.3V5.8m-15 6.2c0 1.8 3.4 3.3 7.5 3.3s7.5-1.5 7.5-3.3"/>',
  folder: '<path d="M3.5 6h6l2 2h9v10.5h-17z"/>',
  clock: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3 1.8"/>',
  alert: '<path d="m12 3 9 17H3L12 3Zm0 6v4m0 3.5h.01"/>',
  info: '<circle cx="12" cy="12" r="8"/><path d="M12 11v5m0-8.5h.01"/>',
  shield: '<path d="m12 2.5 7 3v6.3c0 4.5-2.5 7.8-7 9.7-4.5-1.9-7-5.2-7-9.7V5.5l7-3Z"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
};

const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export function escapeText(value) {
  return String(value ?? '').replace(/[&<>"']/g, symbol => entities[symbol]);
}

export function eventCategoryOptions(categories, selected, emptyLabel) {
  const option = ({ id, label }) =>
    `<option value="${escapeText(id)}" ${String(id) === String(selected) ? 'selected' : ''}>${escapeText(label)}</option>`;
  const sources = categories.filter(item => item.source === 'aurora');
  const groups = categories.filter(item => item.source !== 'aurora');
  return option({ id: '', label: emptyLabel }) +
    (sources.length ? `<optgroup label="Aurora event types">${sources.map(option).join('')}</optgroup>` : '') +
    `<optgroup label="Archive event groups">${groups.map(option).join('')}</optgroup>`;
}

const integer = new Intl.NumberFormat('en-GB');
const decimal = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 });
const gameCalendar = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
const localCalendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });

function number(value) {
  return Number.isFinite(value) ? integer.format(value) : '—';
}

function gameDate(value) {
  if (!value) return 'Date unavailable';
  const day = String(value).match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  if (!day) return escapeText(value);
  const date = new Date(day + 'T00:00:00Z');
  return Number.isNaN(date.getTime()) ? escapeText(value) : gameCalendar.format(date);
}

function localDate(value) {
  if (!value) return 'Awaiting first sync';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? escapeText(value) : localCalendar.format(date);
}

export function icon(name, size = 20) {
  return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">${iconPaths[name] ?? iconPaths.info}</svg>`;
}

function mark() {
  return `<span class="brand-mark">${icon('archive', 30)}</span>`;
}

function motif() {
  return `<div class="orbital-motif" aria-hidden="true"><span class="orbit orbit-outer"></span><span class="orbit orbit-middle"></span><span class="orbit orbit-inner"></span><span class="orbit-axis orbit-axis-x"></span><span class="orbit-axis orbit-axis-y"></span><span class="orbit-star orbit-star-main"></span><span class="orbit-star orbit-star-secondary"></span><span class="orbit-star orbit-star-tertiary"></span></div>`;
}

export const widgetCatalog = {
  exploration: { title: 'Exploration overview', icon: 'stars' },
  survey: { title: 'Survey progress', icon: 'system' },
  discoveries: { title: 'Recent discoveries', icon: 'stars' },
  events: { title: 'Significant events', icon: 'events' },
  suggestions: { title: 'Outstanding event suggestions', icon: 'followups' },
  reports: { title: 'Reports requiring updates', icon: 'reports' },
  notifications: { title: 'Archive alerts', icon: 'notifications' },
};

export function defaultWidgets() {
  return Object.keys(widgetCatalog).map(id => ({ id, visible: true }));
}

export function dashboardWidgets(preferences) {
  const supplied = Array.isArray(preferences) ? preferences : [];
  const seen = new Set();
  const saved = supplied.filter(item => {
    if (!item || !Object.hasOwn(widgetCatalog, item.id) || seen.has(item.id)) return false;
    seen.add(item.id);
    return true;
  });
  return [...saved.map(item => ({ id: item.id, visible: item.visible === true })), ...defaultWidgets().filter(item => !seen.has(item.id))];
}

const pages = {
  dashboard: { title: 'Exploration Dashboard', label: 'Dashboard', icon: 'dashboard' },
  map: { title: 'Galaxy Map', label: 'Galaxy Map', icon: 'map' },
  system: { title: 'System Explorer', label: 'System Explorer', icon: 'system' },
  sectors: { title: 'Sectors', label: 'Sectors', icon: 'sectors' },
  colonies: { title: 'Colonies', label: 'Colonies', icon: 'colonies' },
  terraforming: { title: 'Terraforming Assistant', label: 'Terraforming', icon: 'terraforming' },
  archaeology: { title: 'Archaeology', label: 'Archaeology', icon: 'archaeology' },
  xenotechnology: { title: 'Xenotechnology', label: 'Xenotechnology', icon: 'xenotechnology' },
  xenology: { title: 'Xenology', label: 'Xenology', icon: 'xenology' },
  naval: { title: 'Naval Organisation', label: 'Naval Organisation', icon: 'naval' },
  'ship-class': { title: 'Ship Classes', label: 'Ship Classes', icon: 'fleet', subItem: true },
  commanders: { title: 'Commanders', label: 'Commanders', icon: 'commanders' },
  'government-records': { title: 'Government Records', label: 'Government Records', icon: 'government-records' },
  events: { title: 'Events', label: 'Events', icon: 'events' },
  history: { title: 'Historical Archive', label: 'Historical Archive', icon: 'history' },
  search: { title: 'Archive Search', label: 'Search', icon: 'search' },
  notifications: { title: 'Notification Centre', label: 'Notifications', icon: 'notifications' },
  settings: { title: 'Settings', label: 'Settings', icon: 'settings' },
};

const navigationGroups = {
  cartography: { name: 'Cartography', pages: ['map', 'system'] },
  government: { name: 'Government', pages: ['sectors', 'colonies', 'commanders', 'government-records'] },
  science: { name: 'Science', pages: ['terraforming', 'archaeology', 'xenotechnology'] },
};

function navigationOrder(saved) {
  const order = new Set(Array.isArray(saved) ? saved.filter(id => typeof id === 'string' && Object.hasOwn(pages, id)) : []);
  for (const id of Object.keys(pages)) order.add(id);
  return [...order];
}

export function navigationEntryId(entry) {
  return typeof entry === 'string' ? entry : entry.id;
}

function addNavigationGroup(layout, id, spec) {
  if (layout.some(entry => navigationEntryId(entry) === id)) return layout;
  const namedSections = layout.filter(entry => typeof entry !== 'string' && entry.name.toLowerCase() === spec.name.toLowerCase());
  const existing = namedSections.length === 1 ? namedSections[0] : null;
  const rootMembers = layout.filter(entry => spec.pages.includes(entry));
  const group = {
    id, name: spec.name, collapsed: existing?.collapsed ?? false,
    pages: [...(existing?.pages ?? []), ...rootMembers],
  };
  const anchor = existing ?? rootMembers[0];
  if (!anchor) return [...layout, group];
  return layout.flatMap(entry => entry === anchor ? [group] : rootMembers.includes(entry) ? [] : [entry]);
}

export function navigationLayout(settings) {
  const order = navigationOrder(settings?.navigationOrder);
  const displayed = new Set();
  const sections = new Set();
  function takePage(id) {
    if (typeof id !== 'string' || !Object.hasOwn(pages, id) || displayed.has(id)) return false;
    displayed.add(id);
    return true;
  }
  const layout = [];
  const saved = Array.isArray(settings?.navigationLayout) ? settings.navigationLayout : [];
  for (const entry of saved) {
    if (typeof entry === 'string') {
      if (takePage(entry)) layout.push(entry);
    } else if (typeof entry?.id === 'string' && !sections.has(entry.id)) {
      const builtIn = Object.hasOwn(navigationGroups, entry.id) ? navigationGroups[entry.id] : null;
      const customName = !builtIn && typeof entry.name === 'string' && entry.name.trim();
      if (!builtIn && (!/^section-[1-9][0-9]*$/.test(entry.id) || !customName)) continue;
      sections.add(entry.id);
      layout.push({ id: entry.id, name: builtIn?.name ?? customName, collapsed: entry.collapsed === true,
        pages: Array.isArray(entry.pages) ? entry.pages.filter(takePage) : [] });
    }
  }
  // Introduce the register beside Commanders in existing layouts once. Later moves are explicit.
  const government = layout.find(entry => entry.id === 'government');
  if (government && takePage('government-records')) {
    const commander = government.pages.indexOf('commanders');
    government.pages.splice(commander < 0 ? government.pages.length : commander + 1, 0, 'government-records');
  }
  if (layout.length && !settings?.navigationOrder?.includes('xenology') && takePage('xenology')) {
    const anchor = layout.findIndex(entry => entry.id === 'science');
    layout.splice(anchor < 0 ? layout.length : anchor + 1, 0, 'xenology');
  }
  const complete = [...layout, ...order.filter(takePage)];
  return Object.entries(navigationGroups).reduce((result, [id, spec]) => addNavigationGroup(result, id, spec), complete);
}

function button(action, label, iconName, className = '', attributes = '') {
  return `<button type="button" class="button ${className}" data-action="${action}" ${attributes}>${iconName ? icon(iconName, 17) : ''}<span>${label}</span></button>`;
}

function iconButton(action, label, iconName, attributes = '') {
  return `<button type="button" class="icon-button" aria-label="${escapeText(label)}" title="${escapeText(label)}" data-action="${action}" ${attributes}>${icon(iconName, 18)}</button>`;
}

function notice(message, tone = 'error') {
  if (!message) return '';
  return `<div class="notice notice-${tone}" role="${tone === 'error' ? 'alert' : 'status'}">${icon(tone === 'error' ? 'alert' : tone === 'success' ? 'check' : 'info', 18)}<span>${escapeText(message)}</span></div>`;
}

export function loading(message = 'Opening the archive…', error = '') {
  return `<main class="splash"><div class="splash-card">${mark()}<h1>Galactic Exploration Archive</h1>${error ? notice(error) + button('retry', 'Try again', 'refresh') : `<p role="status">${escapeText(message)}</p>`}</div></main>`;
}

const creditDollars = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const requestDollars = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 6 });

export function apiCreditDisplay(balance) {
  const dollars = (value, format = creditDollars) => value == null ? '—' : format.format(Number(value));
  const unknown = Number(balance?.unknownCount ?? 0);
  const pending = Number(balance?.pendingCount ?? 0);
  const value = balance?.remainingUsd == null ? '—' : dollars(balance.remainingUsd);
  const description = balance?.remainingUsd == null
    ? 'Set a known balance in Settings.'
    : unknown
      ? `${unknown} request${unknown === 1 ? ' has' : 's have'} unknown cost since the last balance was saved.`
      : 'Based on this app’s recorded OpenAI usage.';
  const last = balance?.lastCostUsd != null ? ` Latest request: ${dollars(balance.lastCostUsd, requestDollars)}.` : '';
  const pendingText = pending ? ` ${pending} request${pending === 1 ? ' is' : 's are'} awaiting usage.` : '';
  return {
    value,
    label: unknown ? 'API credits · partial' : 'API credits · est.',
    title: `Estimated API credits ${value}. ${description}${pendingText}`,
    summary: balance?.startingUsd == null
      ? description
      : `Saved balance: ${dollars(balance.startingUsd)}. Estimated spend: ${dollars(balance.spentUsd, requestDollars)}.${last}${pendingText}${unknown ? ' ' + description : ''}`,
  };
}

export function sidebar(state, page, apiCredits) {
  const name = state.settings?.branding?.name || state.identity?.raceTitle || state.identity?.raceName || 'Campaign';
  const unread = state.unreadNotifications || 0;
  const credits = apiCreditDisplay(apiCredits);
  const layout = navigationLayout(state.settings);
  function pageLink(id, previous) {
    const item = pages[id];
    const subItem = item.subItem && previous === 'naval';
    return `<button type="button" class="nav-item${subItem ? ' nav-sub-item' : ''}" data-action="navigate" data-page="${id}" aria-label="${item.label}${id === 'notifications' && unread ? `, ${unread} unread` : ''}" title="${item.label}" ${page === id ? 'aria-current="page"' : ''}>${icon(item.icon, 19)}<span>${item.label}</span>${id === 'notifications' && unread ? `<span class="notification-count" aria-hidden="true">${number(unread)}</span>` : ''}</button>`;
  }
  return `<aside class="sidebar">
    <div class="brand">${mark()}<span>Galactic Exploration<br><strong>Archive</strong></span></div>
    <div class="sidebar-navigation">
      ${button('reorder-navigation', 'Reorder navigation', 'reorder', 'nav-order-control',
        'aria-label="Reorder navigation" title="Reorder navigation" aria-haspopup="dialog"')}
      <nav class="nav" aria-label="Archive sections">
        ${layout.map((entry, index) => {
          if (typeof entry === 'string') return pageLink(entry, layout[index - 1]);
          const label = escapeText(entry.name);
          if (Object.hasOwn(navigationGroups, entry.id)) {
            const childActive = entry.pages.includes(page);
            return `<div class="nav-section">
              <div class="${entry.pages.length ? 'nav-group-header nav-group-header-split' : 'nav-group-header'}">
                <button type="button" class="nav-item nav-group-overview" data-action="navigate" data-page="${entry.id}"
                  aria-label="${label}" title="${label}" ${page === entry.id ? 'aria-current="page"' : ''} ${childActive ? 'data-current-child' : ''}>${icon(entry.id, 19)}<span>${label}</span></button>
                ${entry.pages.length ? `<button type="button" class="nav-item nav-group-disclosure" data-action="navigation-toggle" data-nav-section="${entry.id}"
                  aria-label="Toggle ${label} pages" title="Toggle ${label} pages" aria-expanded="${!entry.collapsed}" aria-controls="nav-${entry.id}">${icon('chevron', 14)}</button>` : ''}
              </div>
              ${entry.pages.length ? `<div class="nav-section-pages" id="nav-${entry.id}" ${entry.collapsed ? 'hidden' : ''}>
                ${entry.pages.map((id, position) => pageLink(id, entry.pages[position - 1])).join('')}
              </div>` : ''}
            </div>`;
          }
          return `<div class="nav-section">
            <button type="button" class="nav-item nav-section-toggle" data-action="navigation-toggle" data-nav-section="${entry.id}"
              aria-label="${label}" title="${label}" aria-expanded="${!entry.collapsed}" aria-controls="nav-${entry.id}" ${entry.pages.includes(page) ? 'data-current-child' : ''}>${icon('folder', 19)}<span>${label}</span>${icon('chevron', 13)}</button>
            <div class="nav-section-pages" id="nav-${entry.id}" ${entry.collapsed ? 'hidden' : ''}>
              ${entry.pages.map((id, position) => pageLink(id, entry.pages[position - 1])).join('')}
            </div>
          </div>`;
        }).join('')}
      </nav>
      <p class="sidebar-navigation-error" data-navigation-error role="alert" hidden></p>
    </div>
    <div class="sidebar-footer">
      <div class="sidebar-empire" title="${escapeText(name)}">${icon('shield', 18)}<span>${escapeText(name)}</span></div>
      ${button('summary', 'Latest sync summary', 'history', 'button-text', `aria-label="Latest sync summary" title="Latest sync summary" ${state.syncSummary ? '' : 'disabled'}`)}
      <div class="sidebar-credits" data-api-credit-panel title="${escapeText(credits.title)}">
        ${icon('billing', 18)}
        <div class="sidebar-credit-amount"><small data-api-credit-label>${escapeText(credits.label)}</small><strong data-api-credit-value aria-live="polite">${escapeText(credits.value)}</strong></div>
      </div>
    </div>
  </aside>`;
}

function metric(label, value, iconName) {
  return `<div class="metric"><span class="metric-icon">${icon(iconName, 17)}</span><span class="metric-value">${number(value)}</span><span class="metric-label">${label}</span></div>`;
}

function explorations(data) {
  return `<div class="metric-grid">
    ${metric('Discovered systems', data.discoveredSystems, 'stars')}
    ${metric('Known planets', data.knownPlanets, 'planet')}
    ${metric('Known moons', data.knownMoons, 'moon')}
    ${metric('Known connections', data.knownJumpConnections, 'connection')}
    ${metric('Colonies', data.colonies, 'colonies')}
  </div>`;
}

function survey(data) {
  if (!Number.isFinite(data.surveyedBodies)) return `<p class="empty-text">Geological survey data is unavailable in this save.</p>`;
  if (!data.totalBodies) return `<p class="empty-text">No known bodies are available for the survey tally.</p>`;
  const percentage = data.surveyedBodies * 100 / data.totalBodies;
  const percentageLabel = percentage > 99.9 && percentage < 100 ? '>99.9' : decimal.format(percentage);
  return `<div class="survey-block">
    <div class="survey-count"><strong>${percentageLabel}<span>%</span></strong><span>${number(data.surveyedBodies)} of ${number(data.totalBodies)} known bodies</span></div>
    <progress value="${escapeText(data.surveyedBodies)}" max="${escapeText(data.totalBodies)}" aria-label="Geological survey progress"></progress>
    <p>Geological survey coverage across known systems.</p>
  </div>`;
}

function recentDiscoveries(data) {
  const records = data.recentDiscoveries ?? [];
  if (!records.length) return `<p class="empty-text">No system discoveries are available from this save.</p>`;
  return `<ul class="record-list">${records.slice(0, 4).map(record => `<li><span class="record-dot"></span><span class="record-name">${escapeText(record.name)}</span><span class="record-date">${gameDate(record.gameDate)}</span></li>`).join('')}</ul>`;
}

function recentEvents(data) {
  const events = data.significantEvents ?? [];
  if (!events.length) return `<p class="empty-text">No verified significant events were imported from the retained log.</p>`;
  return `<ul class="record-list event-list">${events.slice(0, 5).map(event => `<li><span class="record-dot amber"></span><span class="record-name">${escapeText(event.title)}</span><span class="record-date">${gameDate(event.gameDate)}</span></li>`).join('')}</ul>`;
}

function outstanding(value, description) {
  return value == null ? `<p class="empty-text">${description}</p>` : `<strong class="outstanding-count">${number(value)}</strong>`;
}

const widgetRenderers = {
  exploration: explorations,
  survey,
  discoveries: recentDiscoveries,
  events: recentEvents,
  suggestions: data => outstanding(data.outstandingSuggestions, 'Sync to populate the Event Inbox.') +
    button('navigate', 'Open Event Inbox', 'events', 'button-text', 'data-page="events"'),
  reports: data => outstanding(data.reportsNeedingUpdates, 'Sync to check existing dossiers against the latest survey data.'),
  notifications: data => outstanding(data.unreadNotifications, 'No unread notifications.') +
    button('navigate', 'Open Notification Centre', 'notifications', 'button-text', 'data-page="notifications"'),
};

function widget(id, data) {
  const entry = widgetCatalog[id];
  return `<section class="widget widget-${id}" aria-labelledby="widget-${id}"><div class="widget-header">${icon(entry.icon, 18)}<h2 id="widget-${id}">${entry.title}</h2></div>${widgetRenderers[id](data)}</section>`;
}

function dashboard(state) {
  if (!state.dashboard) return `<div class="widget">${notice('No campaign snapshot is available. Sync to import the current save.', 'info')}</div>`;
  const data = { ...state.dashboard, unreadNotifications: state.unreadNotifications || 0 };
  const branding = state.settings?.branding;
  const name = branding?.name || state.identity?.raceTitle || data.gameName;
  const widgets = dashboardWidgets(state.settings?.widgets).filter(item => item.visible);
  return `<section class="campaign-banner" aria-label="Campaign">
      ${motif()}
      <div class="campaign-content"><span class="campaign-caption">${icon('shield', 15)} ${escapeText(branding?.shortName || state.identity?.raceName || 'Campaign')}</span>
        <h2>${escapeText(name)}</h2>
        <p>${gameDate(data.gameDate)}${branding?.species ? ' <span aria-hidden="true">·</span> ' + escapeText(branding.species) : ''}</p>
        ${branding?.motto ? `<p class="campaign-motto">${escapeText(branding.motto)}</p>` : ''}
      </div>
    </section>
    <div class="overview-tools"><div class="sync-timestamp">${icon('clock', 16)} <span>Last synced <strong>${localDate(data.lastSyncedAt)}</strong></span></div>${button('customise', 'Customise dashboard', 'sliders', 'button-text')}</div>
    <div class="widgets">${widgets.length ? widgets.map(item => widget(item.id, data)).join('') : `<section class="widget widget-exploration"><h2>Dashboard widgets hidden</h2>${button('customise', 'Choose widgets', 'sliders', 'button-text')}</section>`}</div>`;
}

function field(label, name, value, options = {}) {
  const { type = 'text', required = false, placeholder = '', maxlength = 120, disabled = false } = options;
  return `<label class="form-field"><span>${label}</span><input name="${name}" type="${type}" value="${escapeText(value)}" placeholder="${escapeText(placeholder)}" maxlength="${maxlength}" ${required ? 'required' : ''} ${disabled ? 'disabled' : ''}></label>`;
}

function brandingFields(branding = {}) {
  return `<div class="form-grid">
    ${field('Civilisation name', 'name', branding.name, { required: true })}
    ${field('Short name', 'shortName', branding.shortName)}
    ${field('Species', 'species', branding.species)}
    ${field('Motto', 'motto', branding.motto)}
    ${field('Organisation', 'organisation', branding.organisation)}
    ${field('Department', 'department', branding.department)}
    ${field('Accent colour (hex)', 'accentColor', branding.accentColor, { placeholder: '#55d6df', maxlength: 7 })}
  </div>`;
}

const reportCategories = {
  dossier: 'Planetary dossiers', scientific: 'Scientific', military: 'Military',
  diplomatic: 'Diplomatic', colonial: 'Colonial', exploration: 'Exploration',
};
const reviewLabels = {
  raceTitle: 'Civilisation title', raceName: 'Civilisation short name', species: 'Species',
  accentColor: 'Accent colour', flagFile: 'Aurora emblem',
};

function reportsSettings(branding, disabled) {
  return `<section class="widget settings-card" id="settings-reports">
    <div class="widget-header">${icon('reports', 18)}<h2>Reports</h2></div>
    <form data-form="save-report-settings">
      <div class="form-grid">
        ${field('Report letterhead', 'letterhead', branding.letterhead, { maxlength: 240, disabled })}
        ${field('Report ID prefix', 'reportPrefix', branding.reportPrefix, { maxlength: 24, disabled })}
        <label class="form-field"><span>Number of digits</span><input type="number" name="reportNumberWidth" min="1" max="12" value="${Number(branding.reportNumberWidth ?? 4)}" required ${disabled ? 'disabled' : ''}></label>
        <label class="form-field"><span>Next report number</span><input type="number" name="reportNextNumber" min="1" value="${Number(branding.reportNextNumber ?? 1)}" required ${disabled ? 'disabled' : ''}></label>
      </div>
      <h3>Default classifications</h3><div class="form-grid">${Object.entries(reportCategories).map(([key, label]) => field(label, `classification-${key}`, branding.classifications?.[key], { maxlength: 80, disabled })).join('')}</div>
      <p class="field-note">Leave the prefix blank to turn off numbering. Defaults apply to future reports.</p>
      <button class="button button-primary" type="submit" ${disabled ? 'disabled' : ''}>Save report settings</button>
    </form>
  </section>`;
}

function backupSettings(settings, view) {
  const prefs = settings.backups ?? {};
  const list = view.backups?.backups ?? [];
  return `<section class="widget settings-card" id="settings-backups">
    <div class="widget-header">${icon('followups', 18)}<h2>Backups</h2></div>
    <form data-form="save-backup-settings"><div class="form-grid">
      <label class="check-line"><input type="checkbox" name="automatic" ${prefs.automatic ? 'checked' : ''}> Back up before sync changes</label>
      <label class="form-field"><span>Backups to retain</span><input type="number" name="retention" min="1" max="30" value="${Number(prefs.retention ?? 5)}" required></label>
    </div><button class="button button-primary" type="submit" ${view.busy ? 'disabled' : ''}>Save backup preferences</button></form>
    <div class="settings-actions">
      ${button('backup-create', 'Backup now', 'database', '', view.busy ? 'disabled' : '')}
      ${button('backup-pick', 'Open backup file', 'folder', '', view.busy ? 'disabled' : '')}
      ${view.backups ? '' : button('backup-list', 'Show saved backups', '', 'button-text', view.busy ? 'disabled' : '')}
    </div>
    ${view.backups && !list.length ? '<p class="field-note">No saved backups yet.</p>' : ''}
    ${list.length ? `<ul class="settings-backup-list">${list.map(item => `<li><strong>${escapeText(item.filename)}</strong><time datetime="${escapeText(item.createdAt)}">${localDate(item.createdAt)}</time>
      ${button('backup-inspect', 'Restore', '', 'button-text', `data-backup-id="${escapeText(item.id)}" ${view.busy ? 'disabled' : ''}`)}
      ${button('backup-export', 'Export', '', 'button-text', `data-backup-id="${escapeText(item.id)}" ${view.busy ? 'disabled' : ''}`)}</li>`).join('')}</ul>` : ''}
  </section>`;
}

function modelField(label, kind, settings, draft, busy) {
  const name = kind + 'Model';
  const menu = settings.modelChoices;
  const current = settings.dossier?.[name] || '';
  const selected = draft[name] || '';
  const rows = [...(menu?.[kind] ?? [])];
  for (const id of [current, selected]) {
    if (id && !rows.some(row => row.id === id)) rows.unshift({ id, unlisted: true });
  }
  const prices = row => row?.rates || 'Rates unavailable';
  const saved = rows.find(row => row.id === current);
  const detail = row => [
    current && current !== row.id && `Saved · ${prices(saved)}`,
    prices(row),
    row.shutdown && `Shutdown ${row.shutdown}`,
  ].filter(Boolean).join(' · ');
  const options = rows.map(row => {
    const tags = [row.id, row.id === current && 'Saved', row.latest && 'Latest in series',
      row.shutdown && `Retires ${row.shutdown}`, row.unlisted && 'Unverified'];
    return `<option value="${escapeText(row.id)}" data-model-detail="${escapeText(detail(row))}"
      ${row.id === selected ? 'selected' : ''}>${escapeText(tags.filter(Boolean).join(' · '))}</option>`;
  }).join('');
  const row = rows.find(item => item.id === selected);
  return `<label class="form-field"><span>${label}</span>
    <select name="${name}" data-change="model-choice" aria-describedby="${name}-detail" ${busy ? 'disabled' : ''}>
      <option value="" ${selected ? '' : 'selected'}>Choose a model</option>${options}
    </select>
    <small class="field-note" aria-live="polite" id="${name}-detail">${row ? escapeText(detail(row)) : ''}</small>
  </label>`;
}

function settingsPage(state, view) {
  const settings = state.settings;
  const path = view.databasePath ?? settings.databasePath;
  const dossier = view.dossierPreferences ?? settings.dossier ?? {};
  const categories = state.eventCategories ?? [];
  const eventGroups = categories.filter(category => category.source !== 'aurora');
  const eventTypes = categories.filter(category => category.source === 'aurora');
  const eventTypeSearch = (view.eventTypeSearch ?? '').trim().toLocaleLowerCase();
  const eventTypeMatches = category => category.label.toLocaleLowerCase().includes(eventTypeSearch);
  const eventCheckbox = category => `<label class="check-line">
    <input type="checkbox" data-change="event-category" data-event-kind="${escapeText(category.id)}"
      ${category.ignored ? '' : 'checked'} ${view.busy ? 'disabled' : ''}> ${escapeText(category.label)}
  </label>`;
  const sections = { database: 'Database', appearance: 'Appearance', ai: 'AI and artwork', credits: 'API credits', reports: 'Reports',
    events: 'Events', colonies: 'Colonies', naval: 'Naval Organisation', identity: 'Civilisation identity', backups: 'Backups', general: 'General' };
  return `<div class="settings-stack">
    <nav class="settings-jump" aria-label="Settings sections">${Object.entries(sections).map(([id, name]) => `<a href="#settings-${id}" data-settings-section="${id}">${name}</a>`).join('')}</nav>
    <section class="widget settings-card" id="settings-database">
      <div class="widget-header">${icon('database', 18)}<h2>Aurora database</h2></div>
      <p>Change the save location for this campaign. Press Sync after saving the path to import its data.</p>
      <form data-form="save-database"><div class="path-row">
        ${field('Database file', 'databasePath', path, { required: true, maxlength: 1200, disabled: view.busy })}
        ${button('browse-settings', 'Browse', 'folder', '', view.busy ? 'disabled' : '')}
      </div><p class="field-note">Archive data is stored separately from Aurora.</p>
      <button class="button button-primary" type="submit" ${view.busy ? 'disabled' : ''}>Save database location</button></form>
    </section>
    <section class="widget settings-card" id="settings-events" aria-labelledby="event-settings-heading">
      <div class="widget-header">${icon('events', 18)}<h2 id="event-settings-heading" tabindex="-1">Event suggestions</h2></div>
      <p>Choose which types of events appear in your inbox and on the Dashboard. All recorded events stay available in the Historical Archive.</p>
      <label class="check-line"><input type="checkbox" data-change="hide-unassigned-personnel" aria-describedby="event-assignment-note" ${settings.events?.hideUnassignedPersonnel ? 'checked' : ''} ${view.busy ? 'disabled' : ''}> Hide events about unassigned personnel</label>
      <p id="event-assignment-note" class="field-note">Applies across event types when the record confirms the person was unassigned at the time.</p>
      <h3 class="event-preference-heading">Aurora event types</h3>
      ${eventTypes.length ? `<label class="form-field"><span>Find an Aurora event type</span>
        <input type="search" data-event-preference-search value="${escapeText(view.eventTypeSearch)}"
          placeholder="Search event types" ${view.busy ? 'disabled' : ''}></label>
        <div class="form-grid event-type-options">${eventTypes.map(category =>
          `<div data-event-type-option ${eventTypeMatches(category) ? '' : 'hidden'}>${eventCheckbox(category)}</div>`).join('')}</div>
        <p class="field-note" role="status" data-event-type-empty
          ${eventTypes.some(eventTypeMatches) ? 'hidden' : ''}>No Aurora event types match.</p>`
        : '<p class="field-note">Sync your Aurora save to load the game’s event types.</p>'}
      <h3 class="event-preference-heading">Archive event groups</h3>
      <p class="field-note">Individual Aurora event type choices take precedence over these group choices.</p>
      <div class="form-grid">${eventGroups.map(eventCheckbox).join('')}</div>
    </section>
    <section class="widget settings-card" id="settings-colonies" aria-labelledby="colony-settings-heading">
      <div class="widget-header">${icon('colonies', 18)}<h2 id="colony-settings-heading">Colonies</h2></div>
      <label class="check-line">
        <input type="checkbox" data-change="show-empty-colonies" aria-describedby="empty-colonies-note"
          ${settings.colonies?.showEmptyColonies === true ? 'checked' : ''} ${view.busy ? 'disabled' : ''}> Show colonies with no facilities
      </label>
      <p id="empty-colonies-note" class="field-note">Include these colonies in the directory and System Explorer.</p>
    </section>
    <section class="widget settings-card" id="settings-naval" aria-labelledby="naval-settings-heading">
      <div class="widget-header">${icon('naval', 18)}<h2 id="naval-settings-heading">Naval Organisation</h2></div>
      <label class="check-line">
        <input type="checkbox" data-change="show-civilian-shipping" aria-describedby="naval-shipping-note"
          ${settings.naval?.showCivilianShipping === true ? 'checked' : ''} ${view.busy ? 'disabled' : ''}> Show civilian shipping
      </label>
      <p id="naval-shipping-note" class="field-note">Include Aurora's civilian shipping lines and their fleets in Naval Organisation.</p>
    </section>
    <section class="widget settings-card" id="settings-ai">
      <div class="widget-header">${icon('reports', 18)}<h2>AI and artwork</h2></div>
      <p>Offline reports use the archive's survey template. Enable OpenAI for optional narrative and image generation.</p>
      <form data-form="save-dossier-settings">
        <label class="check-line"><input type="checkbox" name="useOpenAI" ${dossier.useOpenAI ? 'checked' : ''} ${view.busy ? 'disabled' : ''}> Enable OpenAI generation</label>
        <div class="form-grid">
          ${modelField('Narrative model', 'text', settings, dossier, view.busy)}
          ${modelField('Image model', 'image', settings, dossier, view.busy)}
        </div>
        <div class="field-note">
          ${settings.modelChoices?.account ? 'Showing recognised models listed for your OpenAI project. Access can vary by endpoint.' : 'Showing built-in choices. Project access has not been checked.'}
          ${settings.dossier?.openAIKeyAvailable ? '' : 'Set OPENAI_API_KEY in Windows and restart the app to load your project’s models.'}
          <br>Standard USD per million tokens${settings.modelChoices?.pricingDate ? ' · ' + escapeText(settings.modelChoices.pricingDate) : ''}. Actual costs depend on usage.
          <br>The first OpenAI text request and first image request each check for updates once per app run. Models only change when you save.
        </div>
        <div class="settings-actions">
          <button class="button button-primary" type="submit" ${view.busy ? 'disabled' : ''}>Save AI settings</button>
          ${button('refresh-models', view.busy === 'models' ? 'Refreshing…' : 'Refresh model list', 'refresh', '',
            view.busy || !settings.dossier?.openAIKeyAvailable ? 'disabled' : '')}
        </div>
        ${view.modelStatus ? `<div class="field-note" role="status">${escapeText(view.modelStatus)}</div>` : ''}
      </form>
    </section>
    <section class="widget settings-card" id="settings-credits">
      <div class="widget-header">${icon('billing', 18)}<h2>API credits</h2></div>
      <p>Enter the balance shown by OpenAI. Saving it restarts the sidebar estimate from that amount. Update it after a top-up, renewal, or spending outside the Archive.</p>
      <form data-form="save-api-credits">
        <label class="form-field api-credit-input"><span>Known balance (USD)</span>
          <input name="amountUsd" inputmode="decimal" maxlength="20" placeholder="25.00" value="${escapeText(view.apiCreditAmount)}" required ${view.busy ? 'disabled' : ''}>
        </label>
        <p class="field-note" data-api-credit-summary aria-live="polite">${escapeText(apiCreditDisplay(view.apiCredits).summary)}</p>
        <div class="settings-actions">
          <button class="button button-primary" type="submit" ${view.busy ? 'disabled' : ''}>Save credit balance</button>
          ${button('open-api-billing', 'View API credit balance', '', '', view.busy ? 'disabled' : '')}
        </div>
      </form>
    </section>
    <section class="widget settings-card" id="settings-identity">
      <div class="widget-header">${icon('shield', 18)}<h2>Civilisation identity</h2></div>
      <form data-form="save-branding">${brandingFields(view.branding ?? settings.branding)}
      ${settings.branding?.flagFile ? `<p class="field-note">Aurora emblem file <strong>${escapeText(settings.branding.flagFile)}</strong></p>` : ''}
      <button class="button button-primary" type="submit" ${view.busy ? 'disabled' : ''}>Save identity</button></form>
      <div class="settings-actions">
        ${settings.branding?.emblem?.dataUrl ? `<img class="settings-emblem" src="${escapeText(settings.branding.emblem.dataUrl)}" alt="Custom civilisation emblem">` : ''}
        ${button('choose-emblem', 'Import emblem', 'folder', '', view.busy ? 'disabled' : '')}
        ${settings.branding?.emblem ? button('remove-emblem', 'Remove emblem', '', 'button-text', view.busy ? 'disabled' : '') : ''}
      </div>
      ${state.identityReview?.length ? `<h3>Aurora identity changes</h3><ul class="settings-review-list">${state.identityReview.map(change => `<li><strong>${escapeText(reviewLabels[change.field] ?? change.field)}</strong> · ${escapeText(change.previous ?? 'Blank')} → ${escapeText(change.current ?? 'Blank')}
        ${button('identity-approve', 'Approve', 'check', 'button-text', `data-identity-field="${escapeText(change.field)}" ${view.busy ? 'disabled' : ''}`)}
        ${button('identity-reject', 'Reject', '', 'button-text', `data-identity-field="${escapeText(change.field)}" ${view.busy ? 'disabled' : ''}`)}</li>`).join('')}</ul>` : ''}
    </section>
    ${reportsSettings(settings.branding ?? {}, view.busy)}
    <section class="widget settings-card" id="settings-appearance">
      <div class="widget-header">${icon('sliders', 18)}<h2>Appearance</h2></div>
      <label class="check-line"><input id="reduce-motion" type="checkbox" data-change="motion" ${settings.appearance?.reduceMotion ? 'checked' : ''} ${view.busy ? 'disabled' : ''}> Reduce interface motion</label>
      ${button('customise', 'Customise dashboard', 'dashboard', 'button-text')}
    </section>
    ${backupSettings(settings, view)}
    <section class="widget settings-card" id="settings-general">
      <div class="widget-header">${icon('settings', 18)}<h2>General</h2></div>
      <label class="check-line"><input type="checkbox" data-change="sync-notifications" ${settings.notifications?.syncResults === false ? '' : 'checked'} ${view.busy ? 'disabled' : ''}> Show sync warnings and dossier update alerts in the Notification Centre</label>
    </section>
  </div>`;
}

function pageContent(state, view) {
  switch (view.page) {
    case 'dashboard': return dashboard(state);
    case 'settings': return settingsPage(state, view);
    case 'cartography': return '<div id="cartography-view" class="exploration-mount"></div>';
    case 'government-records': return '<div id="government-records-view" class="exploration-mount"></div>';
    case 'government': return '<div id="government-view" class="exploration-mount"></div>';
    case 'science': return '<div id="science-view" class="exploration-mount"></div>';
    case 'xenology': return '<div id="xenology-view" class="exploration-mount"></div>';
    case 'archaeology': return '<div id="archaeology-view" class="exploration-mount"></div>';
    case 'xenotechnology': return '<div id="xenotechnology-view" class="exploration-mount"></div>';
    case 'map': return '<div id="galaxy-view" class="exploration-mount"></div>';
    case 'system': return '<div id="system-view" class="exploration-mount"></div>';
    case 'sectors': return '<div id="sectors-view" class="exploration-mount"></div>';
    case 'colonies': return '<div id="colonies-view" class="exploration-mount"></div>';
    case 'terraforming': return '<div id="terraforming-view" class="exploration-mount"></div>';
    case 'naval': return '<div id="naval-view" class="exploration-mount"></div>';
    case 'dossier': return '<div id="dossier-view" class="exploration-mount"></div>';
    case 'events': return '<div id="events-view" class="exploration-mount"></div>';
    case 'history': return '<div id="history-view" class="exploration-mount"></div>';
    case 'event-report': return '<div id="event-report-view" class="exploration-mount"></div>';
    case 'stellar-report': return '<div id="stellar-report-view" class="exploration-mount"></div>';
    case 'fleet-report': return '<div id="fleet-report-view" class="exploration-mount"></div>';
    case 'ship': return '<div id="ship-view" class="exploration-mount"></div>';
    case 'ship-report': return '<div id="ship-report-view" class="exploration-mount"></div>';
    case 'sector-report': return '<div id="sector-report-view" class="exploration-mount"></div>';
    case 'colony-report': return '<div id="colony-report-view" class="exploration-mount"></div>';
    case 'commanders': return '<div id="commanders-view" class="exploration-mount"></div>';
    case 'commander-report': return '<div id="commander-report-view" class="exploration-mount"></div>';
    case 'academy-report': return '<div id="academy-report-view" class="exploration-mount"></div>';
    case 'ship-class': return '<div id="ship-class-view" class="exploration-mount"></div>';
    case 'ship-class-report': return '<div id="ship-class-report-view" class="exploration-mount"></div>';
    case 'search': return '<div id="search-view" class="exploration-mount"></div>';
    case 'notifications': return '<div id="notifications-view" class="exploration-mount"></div>';
    case 'artwork': return '<div id="artwork-view" class="exploration-mount"></div>';
    default: return dashboard(state);
  }
}

export function app(state, view) {
  const title = { dossier: 'Planetary dossier', 'event-report': 'Event report', 'fleet-report': 'Fleet report',
    ship: 'Ship details', 'ship-report': 'Ship report', 'colony-report': 'Colony report', 'sector-report': 'Sector report',
    'commander-report': 'Commander report', 'academy-report': 'Academy dossier', 'ship-class-report': 'Ship class report',
    artwork: ({ fleet: 'Fleet artwork', ship: 'Ship artwork', colony: 'Colony artwork', sector: 'Sector artwork',
      commander: 'Commander artwork', academy: 'Academy artwork', 'ship-class': 'Ship class artwork', terraforming: 'Terraforming artwork' })[view.artworkKind] ?? 'Archive artwork',
    'stellar-report': view.starId == null ? 'System report' : 'Star report' }[view.page]
    ?? pages[view.page]?.title ?? navigationGroups[view.page]?.name ?? pages.dashboard.title;
  const activePage = { dossier: view.dossierReturn || 'system',
    'event-report': 'events', 'stellar-report': 'system', 'fleet-report': 'naval',
    ship: 'naval', 'ship-report': 'naval', 'colony-report': 'colonies', 'sector-report': 'sectors',
    'commander-report': 'commanders', 'academy-report': 'commanders', 'ship-class-report': 'ship-class',
    artwork: ({ event: 'events', fleet: 'naval', ship: 'naval', colony: 'colonies', sector: 'sectors',
      commander: 'commanders', academy: 'commanders', 'ship-class': 'ship-class', terraforming: 'terraforming' })[view.artworkKind] ?? 'system' }[view.page] ?? view.page;
  return `<div class="app-shell">
    ${sidebar(state, activePage, view.apiCredits)}
    <main class="main">
      <header class="page-header"><h1 tabindex="-1">${title}</h1><div class="page-actions">
        ${view.busy === 'sync' ? '<span class="busy-text" role="status">Reading Aurora save…</span>' : ''}
        ${button('sync', view.busy === 'sync' ? 'Syncing…' : 'Sync', 'refresh', 'button-primary', view.busy ? 'disabled' : '')}
      </div></header>
      ${notice(view.error)}
      ${notice(view.message, 'success')}
      ${pageContent(state, view)}
    </main>
  </div>`;
}

function setupDatabase(view) {
  const probe = view.probe;
  const game = probe?.games.find(item => item.gameId === view.gameId);
  const players = game?.players ?? [];
  const selected = players.find(item => item.raceId === view.raceId);
  return `<form data-form="probe-database" class="wizard-form">
    <p>Select the SQLite database used by your Aurora campaign. The archive opens it in read-only mode.</p>
    <div class="path-row">
      ${field('Aurora database file', 'databasePath', view.databasePath, { required: true, placeholder: 'Path to AuroraDB.db', maxlength: 1200, disabled: view.busy })}
      ${button('browse-setup', 'Browse', 'folder', '', view.busy ? 'disabled' : '')}
    </div>
    ${probe ? `<div class="form-grid">
      <label class="form-field"><span>Saved game</span><select id="setup-game" data-change="setup-game">${probe.games.map(item => `<option value="${escapeText(item.gameId)}" ${item.gameId === view.gameId ? 'selected' : ''}>${escapeText(item.gameName)}</option>`).join('')}</select></label>
      <label class="form-field"><span>Player civilisation</span><select id="setup-race" data-change="setup-race" ${players.length ? '' : 'disabled'}>${players.length ? players.map(item => `<option value="${escapeText(item.raceId)}" ${item.raceId === view.raceId ? 'selected' : ''}>${escapeText(item.raceTitle || item.raceName)}</option>`).join('') : '<option>No player civilisations found</option>'}</select></label>
    </div>${game?.gameDate ? `<p class="field-note">In-game date <strong>${gameDate(game.gameDate)}</strong></p>` : ''}` : ''}
    ${notice(view.error)}
    <div class="wizard-actions">
      <button class="button ${probe ? '' : 'button-primary'}" type="submit" ${view.busy ? 'disabled' : ''}>${icon('database', 17)} ${view.busy === 'probe' ? 'Validating…' : probe ? 'Revalidate' : 'Validate database'}</button>
      ${probe ? button('setup-next', 'Continue', 'arrow', 'button-primary', selected && !view.busy ? '' : 'disabled') : ''}
    </div>
  </form>`;
}

function setupIdentity(view) {
  return `<form data-form="import-campaign" class="wizard-form">
    <p>Review the identity supplied by Aurora. Fill in any additional details you want to use in the archive.</p>
    ${brandingFields(view.branding)}
    ${view.branding.flagFile ? `<p class="field-note">Aurora emblem file <strong>${escapeText(view.branding.flagFile)}</strong></p>` : ''}
    ${notice(view.error)}
    <div class="wizard-actions">
      ${button('setup-back', 'Back', 'back', '', view.busy ? 'disabled' : '')}
      <button class="button button-primary" type="submit" ${view.busy ? 'disabled' : ''}>${icon('database', 17)} ${view.busy === 'setup' ? 'Importing current save…' : 'Import campaign'}</button>
    </div>
  </form>`;
}

export function setup(view) {
  return `<main class="setup-shell">
    <aside class="setup-intro"><div class="brand">${mark()}<span>Galactic Exploration<br><strong>Archive</strong></span></div>${motif()}
      <ol class="setup-steps" aria-label="Setup steps">
        <li ${view.step === 1 ? 'aria-current="step"' : 'class="complete"'}><span>${view.step === 1 ? '1' : icon('check', 14)}</span>Connect Aurora save</li>
        <li ${view.step === 2 ? 'aria-current="step"' : ''}><span>2</span>Confirm identity</li>
      </ol>
    </aside>
    <section class="setup-main">
      <h1 tabindex="-1">${view.step === 1 ? 'Connect your Aurora save' : 'Confirm civilisation identity'}</h1>
      ${view.step === 1 ? setupDatabase(view) : setupIdentity(view)}
      ${view.step === 1 ? button('backup-pick', 'Restore an archive backup', 'folder', 'button-text', view.busy ? 'disabled' : '') : ''}
    </section>
  </main>`;
}

function dialogHeading(title, closeAttributes = '') {
  return `<header class="dialog-header"><h2 id="dialog-title">${title}</h2>${iconButton('close-dialog', 'Close dialog', 'close', closeAttributes)}</header>`;
}

export function restoreDialog(review, busy, error) {
  return `${dialogHeading('Restore archive backup', busy ? 'disabled' : '')}
    <div class="dialog-content"><dl>
      <dt>File</dt><dd>${escapeText(review.filename)}</dd>
      <dt>Campaign</dt><dd>${escapeText(review.campaignName)}</dd>
      <dt>Civilisation</dt><dd>${escapeText(review.civilisation)}</dd>
      <dt>In-game date</dt><dd>${gameDate(review.gameDate)}</dd>
    </dl><p>Restoring replaces the current archive. If an archive already exists, the app saves a safety copy first.</p>
    ${notice(error)}</div>
    <footer class="dialog-footer">
      ${button('close-dialog', 'Cancel', '', '', busy ? 'disabled' : '')}
      ${button('backup-restore', busy ? 'Restoring…' : 'Restore backup', 'database', 'button-primary', busy ? 'disabled' : '')}
    </footer>`;
}

function summarySection(label, items, describe) {
  const records = items ?? [];
  return `<details class="summary-section"><summary><span>${label}</span><strong>${number(records.length)}</strong>${icon('chevron', 15)}</summary>
    ${records.length ? `<ul>${records.map(item => `<li>${describe(item)}</li>`).join('')}</ul>` : '<p>None in this sync.</p>'}
  </details>`;
}

function reportReview(item) {
  const title = escapeText(item.title || item.name || 'Report');
  const link = Number.isSafeInteger(item.systemId) && Number.isSafeInteger(item.bodyId)
    ? `<button type="button" class="button button-text" data-action="open-review-dossier" data-system-id="${item.systemId}" data-body-id="${item.bodyId}">${title}</button>`
    : title;
  const reasons = Array.isArray(item.reasons) && item.reasons.length
    ? ' · ' + item.reasons.map(escapeText).join(' ')
    : '';
  return link + reasons;
}

function linkedEvent(item) {
  const title = escapeText(item.title);
  return typeof item.id === 'string'
    ? `<button type="button" class="button button-text" data-action="open-sync-event" data-event-id="${escapeText(item.id)}">${title}</button>`
    : title;
}

export function syncSummary(summary) {
  return `${dialogHeading('Latest sync summary')}<div class="dialog-content">
    <p class="summary-date">${icon('clock', 16)} ${localDate(summary.syncedAt)} <span>· Aurora date ${gameDate(summary.gameDate)}</span>${summary.initialImport ? '<span>· Initial import</span>' : ''}</p>
    <div class="summary-sections">
      ${summarySection('Newly discovered systems', summary.newSystems, item => escapeText(item.name))}
      ${summarySection('New jump connections', summary.newJumpConnections, item => escapeText(item.fromName) + ' ↔ ' + escapeText(item.toName))}
      ${summarySection('Survey changes', summary.surveyChanges, item => escapeText(item.name) + ' · ' + number(item.newSurveyCount) + ' newly surveyed')}
      ${summarySection('Colony changes', summary.colonyChanges, item => escapeText(item.name) + (item.kind ? ' · ' + escapeText(item.kind) : ''))}
      ${summarySection('Civilisation identity changes', summary.identityChanges, item => escapeText(item.field) + ' · ' + escapeText(item.previous || 'Unrecorded') + ' → ' + escapeText(item.current || 'Unrecorded'))}
      ${summarySection('Newly detected events', summary.newEvents, linkedEvent)}
      ${summarySection('Reports needing attention', summary.reportsNeedingAttention, reportReview)}
      ${summarySection('Historical milestones', summary.newMilestones, item => escapeText(item.title))}
      ${summarySection('Warnings and incomplete data', summary.warnings, item => escapeText(item))}
    </div>
  </div><footer class="dialog-actions">${button('close-dialog', 'Done', '', 'button-primary')}</footer>`;
}

export function customise(widgets, busy, error) {
  return `${dialogHeading('Customise dashboard', busy ? 'disabled' : '')}<div class="dialog-content">
    <p>Choose which widgets are visible and change their display order.</p>
    ${notice(error)}
    <ul class="widget-editor">${widgets.map((item, index) => {
      const entry = widgetCatalog[item.id];
      return `<li>
        <label class="check-line"><input type="checkbox" data-change="widget-visibility" data-id="${item.id}" ${item.visible ? 'checked' : ''} ${busy ? 'disabled' : ''}> ${entry.title}</label>
        <div class="reorder-buttons">
          ${iconButton('widget-up', 'Move ' + entry.title + ' up', 'up', `data-id="${item.id}" ${busy || index === 0 ? 'disabled' : ''}`)}
          ${iconButton('widget-down', 'Move ' + entry.title + ' down', 'down', `data-id="${item.id}" ${busy || index === widgets.length - 1 ? 'disabled' : ''}`)}
        </div>
      </li>`;
    }).join('')}</ul>
  </div><footer class="dialog-actions">
    ${button('widgets-reset', 'Restore defaults', 'refresh', 'button-text', busy ? 'disabled' : '')}
    ${button('widgets-save', busy ? 'Saving…' : 'Save layout', 'check', 'button-primary', busy ? 'disabled' : '')}
  </footer>`;
}

export function reorderNavigation(layout, busy, error) {
  const disabled = busy ? 'disabled' : '';
  const sections = layout.filter(entry => typeof entry !== 'string');
  function rows(entries, parent = '') {
    return entries.map((entry, index) => {
      const id = navigationEntryId(entry);
      const section = typeof entry !== 'string';
      const builtIn = section && Object.hasOwn(navigationGroups, id);
      const label = section ? entry.name.trim() || 'section' : pages[id].label;
      return `<li class="nav-order-entry">
        <div class="nav-order-row" data-nav-order-id="${id}" data-nav-parent="${parent}" draggable="${!busy}">
          <span class="nav-order-item-label">${icon('grip', 18)}${section && !builtIn
            ? `<input type="text" aria-label="Rename section" value="${escapeText(entry.name)}" maxlength="64" data-action="navigation-rename" data-nav-rename ${disabled}>`
            : `<span>${label}</span>`}</span>
          ${section ? (builtIn ? '' : button('navigation-delete', 'Delete section', '', 'button-text', disabled)) : sections.length ? `
            <label class="nav-order-parent"><span>Move to</span>
              <select data-action="navigation-parent" aria-label="Move ${escapeText(label)} to" ${disabled}>
                <option value="" ${parent ? '' : 'selected'}>Main sidebar</option>
                ${sections.map(group => `<option value="${group.id}" ${parent === group.id ? 'selected' : ''}>${escapeText(group.name.trim() || 'Unnamed section')}</option>`).join('')}
              </select>
            </label>` : ''}
          <div class="reorder-buttons">
            ${iconButton('navigation-up', `Move ${label} up`, 'up', busy || index === 0 ? 'disabled' : '')}
            ${iconButton('navigation-down', `Move ${label} down`, 'down', busy || index === entries.length - 1 ? 'disabled' : '')}
          </div>
        </div>
        ${section && entry.pages.length ? `<ol class="nav-order-members">${rows(entry.pages, id)}</ol>` : ''}
      </li>`;
    }).join('');
  }
  return `${dialogHeading('Reorder navigation', disabled)}<div class="dialog-content">
    <p>Drag items or use the arrow buttons to reorder them. Use the Move to menu to place a page in a section.</p>
    ${notice(error)}
    <form class="nav-order-add" data-form="navigation-add">
      <label class="form-field"><span>Section name</span><input name="sectionName" type="text" required maxlength="64" ${disabled}></label>
      <button type="submit" class="button" ${disabled}>Add section</button>
    </form>
    <ol class="nav-order-editor">${rows(layout)}</ol>
  </div><footer class="dialog-actions nav-order-actions">
    ${button('navigation-reset', 'Reset to default', 'refresh', 'button-text', disabled)}
    ${button('close-dialog', 'Cancel', '', '', disabled)}
    ${button('navigation-save', busy ? 'Saving.' : 'Save layout', 'check', 'button-primary', disabled)}
  </footer>`;
}
