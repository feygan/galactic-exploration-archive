import { escapeText, icon } from './views.js';

const numberFormat = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 3 });
const dateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });
const groups = {
  cartography: {
    title: 'Cartography',
    icon: 'cartography',
    brief: 'Survey briefing',
    pages: [
      ['map', 'Galaxy Map', 'Follow explored jump connections and plan routes.'],
      ['system', 'System Explorer', 'Inspect stars, worlds, surveys and local jump points.'],
    ],
    icons: {
      'Latest discoveries': 'stars', 'Survey queue': 'system', 'Jump frontier': 'connection', 'Route ledger': 'map',
    },
  },
  government: {
    title: 'Government',
    icon: 'government',
    brief: 'Civil administration briefing',
    pages: [
      ['sectors', 'Sectors', 'Review regions, headquarters and sector governors.'],
      ['colonies', 'Colonies', 'Review settlements, industry and planetary governors.'],
      ['commanders', 'Commanders', 'Explore personnel, postings and academies.'],
      ['government-records', 'Government Records', 'Consult the events and reports you have filed.'],
    ],
    icons: {
      'Sector administrations': 'sectors', 'Major settlements': 'colonies',
      'Civil posts': 'shield', 'Personnel branches': 'commanders',
    },
  },
};

const targetFields = { system: 'systemId', sector: 'sectorId', colony: 'colonyId', commander: 'commanderId' };

export function openPages(group) {
  return `<nav class="group-overview-pages" aria-label="${group.title} sections">
    ${group.pages.map(([id, title, description]) => `<button type="button" class="group-overview-page" data-group-page="${id}">
      <span class="group-overview-mark">${icon(id, 20)}</span>
      <span class="group-overview-link-copy"><strong>${title}</strong><small>${description}</small></span>
      ${icon('arrow', 17)}
    </button>`).join('')}
  </nav>`;
}

function datedSnapshot(data) {
  const day = String(data.gameDate ?? '').match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  const date = day ? new Date(day + 'T00:00:00Z') : null;
  const parts = [data.civilisation ? escapeText(data.civilisation) : '',
    date && Number.isFinite(date.getTime()) ? `<time datetime="${day}">${dateFormat.format(date)}</time>` : ''].filter(Boolean);
  return parts.length ? `<p class="group-overview-caption">${parts.join('<span aria-hidden="true"> · </span>')}</p>` : '';
}

export function briefing(group, data, note) {
  return `<section class="group-overview-hero" aria-labelledby="group-overview-brief">
    <div class="group-overview-brief">
      ${datedSnapshot(data)}
      <h2 id="group-overview-brief">${escapeText(note?.title || group.brief)}</h2>
      <p>${escapeText(note?.text || 'Save in Aurora and select Sync to refresh this overview.')}</p>
    </div>
    <div class="group-overview-emblem" aria-hidden="true"><span>${icon(group.icon, 58)}</span></div>
  </section>`;
}

export function metrics(rows) {
  if (!rows.length) return '';
  return `<dl class="group-overview-metrics" aria-label="Overview figures">${rows.map(row => {
    const known = Number.isFinite(row.value);
    const value = known && row.value > 0 && row.value < 0.001 ? '&lt;0.001' : numberFormat.format(row.value);
    return `<div><dt>${escapeText(row.label)}</dt>
      <dd class="group-overview-value${known ? '' : ' group-overview-unknown'}">${known ? value : 'Unavailable'}</dd>
      ${row.detail ? `<dd class="group-overview-detail">${escapeText(row.detail)}</dd>` : ''}
    </div>`;
  }).join('')}</dl>`;
}

function extraBriefings(notes) {
  if (!notes.length) return '';
  return `<div class="group-overview-briefings">${notes.map((note, index) =>
    `<section class="group-overview-note" aria-labelledby="group-overview-note-${index}">
      <h2 id="group-overview-note-${index}">${escapeText(note.title)}</h2>
      <p>${escapeText(note.text)}</p>
    </section>`).join('')}</div>`;
}

function targetFor(kind, id) {
  if (!Object.hasOwn(targetFields, kind) || !Number.isSafeInteger(id) || (kind !== 'system' && id <= 0)) return null;
  return { kind, [targetFields[kind]]: id };
}

function recordRow(item) {
  const kind = item.target?.kind;
  const target = targetFor(kind, item.target?.[targetFields[kind]]);
  const copy = `<span class="group-overview-link-copy"><strong>${escapeText(item.label)}</strong>
    ${item.detail ? `<small>${escapeText(item.detail)}</small>` : ''}</span>`;
  return target
    ? `<li><button type="button" class="group-overview-record" data-group-item="${kind}" data-group-id="${target[targetFields[kind]]}">
      ${copy}${icon('chevron', 16)}</button></li>`
    : `<li class="group-overview-static">${copy}</li>`;
}

function referenceSections(group, sections) {
  if (!sections.length) return '';
  return `<div class="group-overview-references">${sections.map((section, index) =>
    `<section class="widget group-overview-reference" aria-labelledby="group-overview-reference-${index}">
      <div class="widget-header">${icon(group.icons[section.title] || 'reports', 18)}
        <h2 id="group-overview-reference-${index}">${escapeText(section.title)}</h2>
      </div>
      ${section.description ? `<p>${escapeText(section.description)}</p>` : ''}
      ${section.items?.length ? `<ul>${section.items.map(recordRow).join('')}</ul>` : ''}
    </section>`).join('')}</div>`;
}

function statusText(group, error) {
  const explain = error && String(error.message || '').replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
  return `<section class="widget group-overview-status" role="${error ? 'alert' : 'status'}">
    <div class="widget-header">${icon(error ? 'alert' : 'clock', 18)}<h2>${error ? `${group.title} overview unavailable` : 'Loading overview'}</h2></div>
    <p>${escapeText(error ? explain || 'The Archive could not read the current snapshot.' : 'Reading the latest Aurora snapshot.')}</p>
    ${error ? `<button class="button" type="button" data-group-retry>${icon('refresh', 16)}Try again</button>` : ''}
  </section>`;
}

export function createGroupOverviewView({ request, onOpenSection, onOpenItem }) {
  let root, key, groupName;
  let loadToken = 0;

  function render(group, content) {
    root.innerHTML = `<div class="group-overview group-overview-${groupName}">${content}${openPages(group)}</div>`;
  }

  async function load() {
    const group = groups[groupName];
    const token = ++loadToken;
    render(group, statusText(group));
    try {
      const data = await request('groupOverview', { group: groupName });
      if (token !== loadToken) return;
      const [first, ...notes] = data.briefing || [];
      root.innerHTML = `<div class="group-overview group-overview-${groupName}">
        ${briefing(group, data, first)}${metrics(data.metrics || [])}${openPages(group)}
        ${extraBriefings(notes)}${referenceSections(group, data.sections || [])}
      </div>`;
    } catch (error) {
      if (token === loadToken) render(group, statusText(group, error));
    }
  }

  function click(event) {
    const button = event.target.closest('button[data-group-page], button[data-group-item], button[data-group-retry]');
    if (!button) return;
    const { groupPage, groupItem, groupId } = button.dataset;
    if (groups[groupName].pages.some(([id]) => id === groupPage)) {
      onOpenSection?.(groupPage);
    } else if (groupItem) {
      const target = targetFor(groupItem, Number(groupId));
      if (target) onOpenItem?.(target);
    } else if (button.hasAttribute('data-group-retry')) {
      void load();
    }
  }

  function unmount() {
    root?.removeEventListener('click', click);
    loadToken++;
    root = key = groupName = null;
  }

  return {
    mount(container, { group, revision, campaignKey }) {
      const nextKey = JSON.stringify([group, revision, campaignKey]);
      if (!Object.hasOwn(groups, group) || (root === container && key === nextKey)) return;
      unmount();
      root = container;
      key = nextKey;
      groupName = group;
      root.addEventListener('click', click);
      void load();
    },
    unmount,
  };
}
