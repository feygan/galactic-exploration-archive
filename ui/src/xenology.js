import { escapeText as e, icon } from './views.js';
import { mountXenoReports } from './xeno-reports.js';

const groups = {
  overview: ['Overview', 'xenology'],
  civilisations: ['Civilisations', 'government'],
  species: ['Species', 'biosphere'],
  special: ['Special entities', 'xenotechnology'],
  lost: ['Lost civilisations', 'archaeology'],
  unidentified: ['Unidentified', 'search'],
};
const panels = {
  intelligence: 'Intelligence', links: 'Relationships', lore: 'Lore', history: 'History', reports: 'Reports & artwork',
};
const cardPanels = { intelligence: panels.intelligence, history: panels.history, reports: panels.reports };
const cardIcons = new Map([['ship-class', 'fleet'], ['ground-class', 'shield']]);
const dossier = item => ({ sections: [], timeline: [], topics: [], links: [], lore: {}, ...item });
const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const pageSize = 8;
const fresh = () => ({ group: 'overview', query: '', filter: '', offset: 0, selected: null, panel: 'intelligence' });
const reviews = entry => Object.values(entry.lore || {}).filter(lore => lore.review).length;
const needsReview = entry => Boolean(entry.conflict || reviews(entry));
const tentative = entry => ['Suspected', 'Probable', 'Highly probable'].includes(entry.assessment?.status);
const estimate = entry => [entry.assessment.status, entry.assessment.label].filter(Boolean).join(' · ');
const type = (entry, data) => entry.classificationLabel || data.classes[entry.classification] || 'Unidentified';
const groupFor = (entry, data) => entry.kind === 'species' ? 'species' :
  entry.kind === 'ruin' ? 'lost' : data.groups[entry.classification] || 'unidentified';
const label = (entry, data) => [entry.name, type(entry, data)].join(' · ');
const normalise = text => String(text || '').trim().toLocaleLowerCase();
const message = error => error?.message?.replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '') ||
  'The Archive could not complete that action. Try again after Sync.';

function date(value) {
  const day = String(value ?? '').match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  const parsed = new Date(day);
  return Number.isFinite(parsed.getTime()) ? calendar.format(parsed) : 'Date unknown';
}

// Index only visible descriptions. Internal IDs, file names and image data never participate in search.
function assessmentText({ assessment }) {
  if (!assessment?.status) return '';
  return normalise([assessment.status, assessment.label, assessment.reasons,
    assessment.limits, assessment.alternatives, assessment.requirements].flat().join(' '));
}

const hasEvidence = row => row.support?.length || row.against?.length;

function profileText(profile) {
  // A blank comparison row appears for every race. Indexing its label would
  // make every dossier match a search for any potential identity.
  const active = profile.categories?.filter(hasEvidence);
  if (!hasEvidence(profile) && !active?.length) return '';
  const facts = active?.length ? active.flatMap(row => [row.label, ...(row.support || []), ...(row.against || [])]) :
    [profile.support, profile.against].flat();
  return normalise([profile.label, profile.verdict, ...facts].join(' '));
}

function encounterText(encounters) {
  if (!encounters) return '';
  return normalise([encounters.systems, encounters.summary, encounters.first, encounters.last,
    ...(encounters.history || []).flatMap(({ date, text }) => [date, text])].flat().join(' '));
}

function rowCard(entry, row, data) {
  const card = data.cardById.get(row.cardId);
  return card?.parentId === entry.id ? card : null;
}

function rowText(entry, row, data) {
  return normalise([row.label, row.value, rowCard(entry, row, data)?.text].join(' '));
}

function searchText(entry, data) {
  return normalise([label(entry, data), entry.conflict, assessmentText(entry),
    ...(entry.assessment?.profiles || []).map(profileText), ...(entry.assessment?.references || []),
    encounterText(entry.encounters),
    ...entry.sections.flatMap(({ title, rows }) => [title, ...rows.map(row => rowText(entry, row, data))]),
    ...entry.timeline.map(row => row.text),
    ...Object.entries(entry.lore).map(([topic, lore]) => [topic, lore.text].join(' ')),
  ].join(' '));
}

function button(action, title, value = '', style = '', mark = '') {
  return `<button type="button" class="button ${style}" data-xe-act="${action}" data-xe-value="${e(value)}">${mark ? icon(mark, 15) : ''}${e(title)}</button>`;
}

function imageUrl(src) {
  return /^data:image\/(?:bmp|png|jpeg|webp|gif);base64,[a-z0-9+/]+=*$/i.test(src || '') ? src : '';
}

function portrait(entry, data, small = false) {
  const picture = imageUrl(entry.portrait) || imageUrl(entry.flag);
  const mark = cardIcons.get(entry.kind) || groups[groupFor(entry, data)][1];
  const image = picture ? `<img src="${picture}" alt="">` : icon(mark, small ? 19 : 43);
  if (picture && !small) return `<button type="button" class="xe-photo" data-xe-act="portrait"
    aria-label="Enlarge ${imageUrl(entry.portrait) ? 'portrait' : 'flag'} of ${e(entry.name)}">${image}</button>`;
  return `<span class="xe-photo${small ? ' xe-thumb' : ''}">${image}</span>`;
}

function shell(data, state) {
  const entries = data.entries;
  const attention = entries.filter(needsReview).length;
  const counts = { overview: entries.length };
  for (const entry of entries) {
    const key = groupFor(entry, data);
    counts[key] = (counts[key] || 0) + 1;
  }
  return `<div class="xe">
    <section class="xe-command">
      <div><small>${e(data.civilisation)} · ${date(data.gameDate)}</small>
      <h2>Contact register</h2></div>
      <div class="xe-actions">
        ${attention ? button('review', `${attention} to review`, '', 'xe-amber', 'alert') : ''}
        ${button('check', 'Check relationships', '', '', 'connection')}
        ${button('create', 'New entry', '', 'button-primary', 'stars')}
      </div>
    </section>
    ${data.syncRequired ? '<p class="xe-note" role="status">Save in Aurora and select Sync to load intelligence for this civilisation. Earlier observations may be incomplete.</p>' : ''}
    <p class="xe-flash" role="status" data-xe-message></p>
    <nav class="xe-tabs" aria-label="Xenology registers">
      ${Object.entries(groups).map(([key, [name, mark]]) => `<button type="button" data-xe-act="group"
        data-xe-value="${key}" aria-pressed="${state.group === key}">
        ${icon(mark, 17)} <span>${name}</span><strong>${counts[key] || 0}</strong></button>`).join('')}
    </nav>
    <div class="xe-split">
      <section class="xe-directory" aria-label="Find a dossier">
        <label class="form-field"><span>Search ${groups[state.group][0].toLowerCase()}</span>
          <input type="search" data-xe-query value="${e(state.query)}" placeholder="Search dossier contents"></label>
        <label class="form-field"><select aria-label="Filter entries" data-xe-filter>
          ${[['', 'All entries'], ['tentative', 'Tentative identifications'], ['review', 'Needs review'],
            ['assigned', 'Reclassified'], ['manual', 'Player entries'],
            ...Object.entries(data.classes).filter(([key]) => entries.some(entry => entry.classification === key))]
            .map(([key, title]) => `<option value="${e(key)}" ${key === state.filter ? 'selected' : ''}>${e(title)}</option>`).join('')}
        </select></label>
        <div class="xe-line"><small data-xe-count role="status"></small>${button('clear', 'Clear', '', 'button-text')}</div>
        <div data-xe-list></div>
      </section>
      <article class="xe-reader widget" data-xe-detail></article>
    </div>
    <dialog data-xe-dialog aria-labelledby="xe-title"></dialog>
  </div>`;
}

function thumbnail(entry, data, selected) {
  const status = entry.assessment?.status;
  return `<button type="button" class="xe-record" data-xe-act="select" data-xe-value="${e(entry.id)}"
    aria-pressed="${selected}">${portrait(entry, data, true)}
    <span><strong>${e(entry.name)}</strong><small>${e(type(entry, data))}</small>
    ${tentative(entry) ? `<small class="xe-amber">${e(estimate(entry))}</small>` :
      status && status !== 'Unidentified' ? `<small class="xe-aqua">${e(status)}</small>` : ''}
    ${needsReview(entry) ? '<small class="xe-amber">Needs review</small>' :
      entry.assigned && !status ? '<small class="xe-aqua">Reclassified</small>' :
        entry.stale ? '<small>Last known record</small>' : ''}</span>
    ${icon('chevron', 14)}
  </button>`;
}

function header(entry, data, panel, parent) {
  const flag = imageUrl(entry.flag);
  const actions = parent ? button('parent', 'Back to ' + parent.name, '', 'button-text xe-parent', 'back') :
    button('classify', 'Edit classification', '', '', 'sliders') + button('rename', 'Rename', '', 'button-text') +
    (entry.manual ? button('remove', 'Delete entry', '', 'button-text xe-danger') : '');
  return `<header class="xe-profile">
    ${portrait(entry, data)}
    <div class="xe-id">
      <div class="xe-actions"><span class="xe-tag">${e(type(entry, data))}</span>
        ${entry.assigned ? '<small class="xe-aqua">Reclassified in GEA</small>' : ''}
        ${entry.manual ? '<small>Player entry</small>' : ''}</div>
      <h2 tabindex="-1">${flag && imageUrl(entry.portrait) ? `<img src="${flag}" alt="">` : ''}${e(entry.name)}</h2>
      ${entry.assigned ? `<p class="field-note">Original classification · ${e(data.classes[entry.automatic] || entry.automatic || 'Unknown')}</p>` : ''}
      <div class="xe-actions">${actions}</div>
    </div>
  </header>
  ${entry.conflict ? `<p class="xe-note">${icon('alert', 15)} ${e(entry.conflict)}</p>` : ''}
  ${entry.stale ? '<p class="xe-note">This entry was absent from the latest Sync. The dossier shows the last known observations.</p>' : ''}
  <nav class="xe-subnav" aria-label="Dossier sections">
    ${Object.entries(parent ? cardPanels : panels).map(([key, title]) => `<button type="button" data-xe-act="panel"
      data-xe-value="${key}" aria-pressed="${key === panel}">${title}${key === 'links' && entry.links.length ? ` · ${entry.links.length}` : ''}
      ${key === 'lore' && reviews(entry) ? `<span class="xe-amber"> · ${reviews(entry)} to review</span>` : ''}</button>`).join('')}
  </nav>`;
}

function locationButtons(row) {
  if (row.systemId == null) return '';
  return `<div class="xe-actions">
    ${button('system', 'System Explorer', JSON.stringify([row.systemId, row.bodyId ?? null]), 'button-text', 'system')}
    ${row.bodyId == null ? '' : button('dossier', 'Planetary dossier', JSON.stringify([row.systemId, row.bodyId]), 'button-text', 'planet')}
  </div>`;
}

function factsRow(title, items) {
  if (!items?.length) return '';
  return `<div><dt>${title}</dt><dd>${items.length === 1 ?
    e(items[0]) : `<ul>${items.map(item => `<li>${e(item)}</li>`).join('')}</ul>`}</dd></div>`;
}

function assessmentPanel(entry, data, needle) {
  const assessment = entry.assessment;
  if (!assessment?.status) return '';
  const { candidate, reasons = [], limits = [], alternatives = [] } = assessment;
  const provisional = tentative(entry);
  const open = provisional || assessment.status === 'Unidentified' || (needle && assessmentText(entry).includes(needle));
  const review = provisional && candidate && candidate !== entry.classification && Object.hasOwn(data.classes, candidate);
  return `<details class="xe-facts xe-assessment${provisional ? ' xe-tentative' : ''}" ${open ? 'open' : ''}>
    <summary>Intelligence assessment <span class="xe-tag">${e(estimate(entry))}</span></summary>
    <dl>${factsRow('Evidence', reasons)}${factsRow('Limitations', limits)}${factsRow('Other possibilities', alternatives)}
      ${factsRow('Intelligence requirements', assessment.requirements)}</dl>
    ${provisional ? `<div class="xe-line"><small>This assessment leaves the classification and links unchanged.</small>
      ${review ? button('classify', 'Review as ' + data.classes[candidate], candidate, 'button-text', 'sliders') : ''}</div>` : ''}
  </details>`;
}

function signedPoints(score) {
  if (!Number.isSafeInteger(score)) return '—';
  return `${score > 0 ? '+' : ''}${score} ${Math.abs(score) === 1 ? 'pt' : 'pts'}`;
}

function profileEvidence({ categories, support, against }) {
  if (!categories?.length) {
    const facts = factsRow('Evidence for', support) + factsRow('Evidence against', against);
    return facts ? `<dl>${facts}</dl>` : '<p class="xe-method">No evidence for or against this profile yet.</p>';
  }
  // A zero subtotal may contain competing observations. Keep those rows
  // expanded and group only categories with no scored observations.
  const empty = categories.filter(row => !hasEvidence(row)).map(row => row.label);
  return `<dl class="xe-breakdown">
    ${categories.filter(hasEvidence).map(row => `<div>
      <dt>${e(row.label)} <strong class="xe-subtotal">${signedPoints(row.score)}</strong></dt>
      <dd><ul>
        ${(row.support || []).map(item => `<li>${e(item)}</li>`).join('')}
        ${(row.against || []).map(item => `<li class="xe-amber">${e(item)}</li>`).join('')}
      </ul></dd>
    </div>`).join('')}
    ${empty.length ? `<div class="xe-unscored">
      <dt>No scored evidence <strong class="xe-subtotal">0 pts</strong></dt>
      <dd>${e(empty.join(' · '))}</dd>
    </div>` : ''}
  </dl>`;
}

function profilesPanel({ assessment }, needle) {
  const { profiles = [], references = [] } = assessment || {};
  if (!profiles.length && !references.length) return '';
  const matches = profile => needle && profileText(profile).includes(needle);
  const open = profiles.some(matches) || (needle && references.some(item => normalise(item).includes(needle)));
  return `<details class="xe-facts xe-profiles" ${open ? 'open' : ''}>
    <summary>Behavioural profiles <small>${profiles.length ? profiles.length + ' compared' : ''}</small></summary>
    ${profiles.length ? '<p class="xe-method">Positive points support a profile. Negative points count against it. Open a profile to see how the evidence adds up.</p>' : ''}
    ${profiles.map(profile => {
      const { label, score, verdict } = profile;
      return `<details class="xe-comparison" ${matches(profile) ? 'open' : ''}>
        <summary><span>${e(label)}</span><span class="xe-verdict">${e(verdict)}</span>
          <strong class="xe-points">${signedPoints(score)}</strong></summary>
        ${profileEvidence(profile)}
      </details>`;
    }).join('')}
    ${references.length ? `<dl>${factsRow('Reference contacts', references)}</dl>` : ''}
  </details>`;
}

function encounterPanel({ encounters }, needle) {
  if (!encounters) return '';
  const { first, last, count, systems = [], summary = [], history = [] } = encounters;
  if (!count && !systems.length && !summary.length && !history.length && !first && !last) return '';
  const totals = [];
  if (Number.isSafeInteger(count) && count >= 0) totals.push(`${count} ${count === 1 ? 'encounter' : 'encounters'}`);
  if (systems.length) totals.push(`${systems.length} ${systems.length === 1 ? 'system' : 'systems'}`);
  const open = needle && encounterText(encounters).includes(needle);
  const hits = open ? history.filter(row => normalise(row.date + ' ' + row.text).includes(needle)) : [];
  return `<details class="xe-facts xe-encounters" ${open ? 'open' : ''}>
    <summary>Encounter record <small>${totals.join(' · ')}</small></summary>
    <dl>${first ? factsRow('First recorded', [date(first)]) : ''}${last ? factsRow('Last recorded', [date(last)]) : ''}
      ${systems.length ? factsRow('Systems', [systems.join(', ')]) : ''}${factsRow('Observations', summary)}
      ${factsRow('Matching encounters', hits.slice(0, 3).map(row => date(row.date) + ' · ' + row.text))}</dl>
    ${history.length ? button('panel', 'View encounter history', 'history', 'button-text', 'arrow') : ''}
  </details>`;
}

function observationRow(entry, row, data, needle) {
  const card = rowCard(entry, row, data);
  const matched = card && needle && rowText(entry, row, data).includes(needle);
  const title = card ? `<button type="button" class="xe-card" data-xe-act="card" data-xe-value="${e(card.id)}"
    aria-label="Open ${e(row.label)} · ${e(type(card, data))}">
    ${icon(cardIcons.get(card.kind), 16)}<span>${e(row.label)}</span>${icon('chevron', 14)}</button>` : e(row.label);
  return `<div${card ? ` class="xe-observation${matched ? ' xe-match' : ''}"` : ''}>
    <dt>${title}</dt><dd><span>${e(row.value ?? 'Unknown')}</span>
    ${row.status && row.value !== row.status ? `<span class="xe-certainty${['Suspected', 'Outdated'].includes(row.status) ? ' xe-amber' : ''}">${e(row.status)}</span>` : ''}
    ${locationButtons(row)}</dd></div>`;
}

function intelligence(entry, data, query) {
  const needle = normalise(query);
  const sections = entry.sections.filter(section => section.rows?.length);
  const encounters = encounterPanel(entry, needle);
  return `<div class="xe-stack">
    ${assessmentPanel(entry, data, needle)}
    ${profilesPanel(entry, needle)}
    ${encounters}
    ${sections.map(({ title, rows }, index) => {
      const matched = needle && (normalise(title).includes(needle) ||
        rows.some(row => rowText(entry, row, data).includes(needle)));
      return `<details class="xe-facts" ${index < 2 || matched ? 'open' : ''}>
        <summary>${e(title)} <small>${rows.length}</small></summary>
        <dl>${rows.map(row => observationRow(entry, row, data, needle)).join('')}</dl>
      </details>`;
    }).join('')}
    ${sections.length || encounters ? '' : `<p class="field-note">${entry.manual ?
      'You created this dossier in GEA. Link existing records in Relationships or write a history in Lore.' :
      'Save in Aurora and select Sync after further contact to update this dossier.'}</p>`}
    ${entry.kind === 'ruin' ? `<div class="xe-actions">${button('archaeology', 'Archaeology register', '', '', 'archaeology')}</div>` : ''}
    ${!entry.parentId && entry.links.length ? button('panel', `Explore relationships · ${entry.links.length}`, 'links', 'button-text', 'connection') : ''}
  </div>`;
}

function relationships(entry, byId) {
  const linked = new Set(entry.links);
  const available = [...byId.values()].filter(item => item.id !== entry.id && !linked.has(item.id));
  const linkedEntries = entry.links.map(key => byId.get(key)).filter(Boolean);
  return `<div class="xe-stack"><p class="field-note">Relationships run in both directions. Open a related dossier to inspect its evidence or link a known species, civilisation or site history.</p>
    ${linkedEntries.map(item => `<div class="xe-line xe-pair">
      ${button('related', item.name, item.id, 'button-text', 'arrow')}
      <small>${e(item.classificationLabel)}</small>${button('unlink', 'Unlink', item.id, 'button-text xe-danger')}</div>`).join('') ||
      '<p>No linked dossiers yet.</p>'}
    ${available.length ? `<div class="xe-linker">
      <label class="form-field"><span>Link another dossier</span><select data-xe-target>
        ${available.map(item => `<option value="${e(item.id)}">${e(item.name)} · ${e(item.classificationLabel)}</option>`).join('')}
      </select></label>${button('link', 'Link', '', '', 'connection')}</div>` : ''}
    <div class="xe-actions">${button('check', 'Check relationships', '', 'button-text', 'check')}</div>
  </div>`;
}

function history(entry, count) {
  const encounters = entry.encounters?.history || [];
  const seen = new Set(encounters.map(row => row.date + '\n' + row.text));
  const rows = [...encounters.map(row => ({ ...row, kind: 'encounter' })),
    ...entry.timeline.filter(row => !seen.has(row.date + '\n' + row.text)).reverse()]
    .sort((a, b) => String(b.date || '').localeCompare(a.date || ''));
  if (!rows.length) return '<p class="field-note">No encounters or changes have been recorded yet.</p>';
  return `<ol class="xe-history">${rows.slice(0, count).map(row =>
    `<li><time>${date(row.date)}</time><div>${row.kind === 'encounter' ? '<span class="xe-tag">Encounter</span> ' : ''}${e(row.text)}${locationButtons(row)}</div></li>`).join('')}</ol>
    ${rows.length > count ? button('older', `Earlier entries · ${rows.length - count} remaining`, '', 'button-text', 'down') : ''}`;
}

function lore(entry, data) {
  const topics = new Set([...Object.keys(entry.lore), ...(entry.topics || [])]);
  const ai = data.providers?.openai;
  const online = ai?.available && ai.textModel;
  const sources = { local: 'Local interpretation', openai: 'AI interpretation', manual: 'Player defined', player: 'Player defined' };
  return `<div class="xe-stack">
    <p class="field-note">Lore is an interpretation. Saved chapters inform future reports and artwork.
      ${online ? `OpenAI uses ${e(ai.textModel)} and costs API credits.` : 'Choose a text model and enable OpenAI in Settings for AI writing.'}</p>
    ${[...topics].map((topic, i) => {
      const note = entry.lore[topic];
      const active = entry.topics.includes(topic);
      return `<section class="xe-lore" data-xe-chapter="${i}" tabindex="-1">
        <div class="xe-line"><h3>${e(topic)}</h3>
          ${note ? `<small>${e(sources[note.source] || note.source || 'Archive lore')} · ${date(note.date)}</small>` : ''}</div>
        ${!active ? '<p class="xe-note">Archived topic. Future reports and artwork exclude this chapter while it falls outside the current classification.</p>' :
          note?.review ? '<p class="xe-note">Review this chapter before reusing it. Edit and save to approve it for future reports and artwork.</p>' : ''}
        ${note ? `<p class="xe-story">${e(note.text)}</p>` : ''}
        <div class="xe-actions">
          ${button('write', note ? 'Edit' : 'Write', topic)}
          ${active ? button('local', note ? 'Regenerate locally' : 'Generate locally', topic, 'button-text') : ''}
          ${active && online ? button('openai', note ? 'Regenerate with OpenAI' : 'Generate with OpenAI', topic, 'button-text', 'stars') : ''}
          ${note ? button('deleteLore', 'Delete', topic, 'button-text xe-danger') : ''}
        </div>
      </section>`;
    }).join('') || '<p>No topics are available for this classification yet.</p>'}
  </div>`;
}

function classificationFields(data, entry, proposed) {
  const selected = proposed || entry?.classification || 'unknown';
  return `<label class="form-field"><span>Classification in GEA</span>
    <select data-xe-class>${Object.entries(data.classes).map(([key, title]) =>
      `<option value="${e(key)}" ${key === selected ? 'selected' : ''}>${e(title)}</option>`).join('')}</select></label>
    <label class="form-field" data-xe-custom-wrap ${selected === 'custom' ? '' : 'hidden'}><span>Custom classification</span>
      <input data-xe-custom maxlength="80" value="${e(entry?.customLabel)}"></label>`;
}

function nameField(entry) {
  return `<label class="form-field"><span>Display name</span>
    <input data-xe-name maxlength="120" value="${e(entry?.name)}" autofocus></label>`;
}

export function createXenologyView(deps) {
  const { request, onOpenSection, onOpenDossier, onOpenSystem } = deps;
  let root, key, campaign, listeners, data, current, byId, index, pending, cleanupReports, reportId;
  let state = fresh(), version = 0, busy = false, count = 30;
  const find = slot => root?.querySelector(`[data-xe-${slot}]`);
  const cardRows = () => [...find('detail').querySelectorAll('[data-xe-act="card"]')];

  function closeReports() {
    if (typeof cleanupReports === 'function') cleanupReports();
    cleanupReports = null;
  }

  function detail(focus = false) {
    closeReports();
    const reader = find('detail');
    if (!current) {
      const empty = !data.entries.length;
      reader.innerHTML = `<div class="xe-empty">${icon(groups[state.group][1], 36)}
        <h2>${empty ? 'Awaiting first contact' : 'No matching dossiers'}</h2>
        <p>${empty ? 'Save in Aurora and select Sync after discovering another civilisation. You can also create a dossier of your own.' :
          'Search all registers or adjust the filters to find another record.'}</p>
        ${empty ? button('create', 'New entry') : button('group', 'Show all entries', 'overview')}</div>`;
      return;
    }
    const panel = state.panel;
    const content = {
      intelligence: () => intelligence(current, data, state.query), links: () => relationships(current, byId),
      lore: () => lore(current, data), history: () => history(current, count),
      reports: () => '<div data-xe-reports></div>',
    }[panel]();
    const parent = byId.get(current.parentId);
    reader.innerHTML = `${header(current, data, panel, parent)}<div class="xe-body">${content}</div>`;
    if (panel === 'reports') {
      cleanupReports = mountXenoReports(find('reports'), { ...deps, entry: current, reportId, onChange: () => {} });
      reportId = null;
    }
    if (focus) reader.querySelector('h2')?.focus();
  }

  function show(focus = false) {
    const query = normalise(state.query);
    const rows = index.filter(({ entry, group, text }) => {
      if (state.group !== 'overview' && state.group !== group) return false;
      if (query && !text.includes(query)) return false;
      if (state.filter === 'tentative') return tentative(entry);
      if (state.filter === 'review') return needsReview(entry);
      if (state.filter === 'assigned' || state.filter === 'manual') return entry[state.filter];
      return !state.filter || state.filter === entry.classification;
    });
    // Class cards share the owning contact's place in the directory.
    const card = data.cardById.get(state.selected);
    const selected = rows.findIndex(({ entry }) => entry.id === (card?.parentId || state.selected));
    if (selected >= 0) state.offset = Math.floor(selected / pageSize) * pageSize;
    if (state.offset >= rows.length) state.offset = 0;
    const visible = rows.slice(state.offset, state.offset + pageSize);
    const contact = (rows[selected] || visible[0])?.entry;
    current = card && selected >= 0 ? card : contact;
    state.selected = current?.id;
    find('count').textContent = rows.length ? `${state.offset + 1}–${state.offset + visible.length} of ${rows.length}` : 'No results';
    find('list').innerHTML = visible.map(({ entry }) => thumbnail(entry, data, entry === contact)).join('') +
      (rows.length > pageSize ? `<div class="xe-line">
        ${state.offset ? button('step', 'Previous', -1) : '<span></span>'}
        ${state.offset + pageSize < rows.length ? button('step', 'Next', 1) : ''}</div>` : '');
    detail(focus);
  }

  function draw(result, notification = '') {
    data = { classes: {}, groups: {}, ...result, cardById: new Map() };
    data.entries = (result.entries || []).map(dossier).sort((a, b) => a.name.localeCompare(b.name, 'en-GB', { numeric: true }));
    byId = new Map(data.entries.map(item => [item.id, item]));
    for (const item of result.cards || []) {
      if (!item.id || !cardIcons.has(item.kind) || !byId.has(item.parentId) || byId.has(item.id)) continue;
      const card = dossier(item);
      card.text = searchText(card, data);
      data.cardById.set(card.id, card);
    }
    index = data.entries.map(entry => ({ entry, group: groupFor(entry, data), text: searchText(entry, data) }));
    if (state.selected && !byId.has(state.selected) && !data.cardById.has(state.selected)) {
      state = fresh();
      reportId = null;
      notification ||= 'This entry is no longer in the register.';
    }
    root.innerHTML = shell(data, state);
    show();
    find('message').textContent = notification;
  }

  async function load() {
    const token = ++version;
    root.innerHTML = '<p class="widget" role="status">Reading the contact register…</p>';
    try {
      const result = await request('xenology', {});
      if (token === version) draw(result);
    } catch (error) {
      if (token !== version) return;
      root.innerHTML = `<section class="widget" role="alert"><p>${e(message(error))}</p>
        ${button('retry', 'Try again', '', '', 'refresh')}</section>`;
    }
  }

  function dialog(title, body, actions = '', input = null) {
    pending = input;
    const box = find('dialog');
    box.innerHTML = `<header class="dialog-header"><h2 id="xe-title">${e(title)}</h2></header>
      <div class="dialog-content">${body}<p class="xe-error" role="alert" data-xe-error></p></div>
      <footer class="dialog-actions">${button('close', actions ? 'Cancel' : 'Close')}${actions}</footer>`;
    if (!box.open) box.showModal();
    else box.querySelector('button')?.focus();
    box.scrollTop = 0;
  }

  function edit(action, value) {
    const input = { entryId: current?.id, version: current?.version };
    const confirm = (name, deleting) => button('confirm', name, '', deleting ? 'xe-danger' : 'button-primary');
    if (action === 'create') {
      return dialog('New entry', nameField() + classificationFields(data) +
        '<p>GEA keeps this dossier alongside synced entries. Link related records after saving.</p>', button('add', 'Create entry', '', 'button-primary'));
    }
    const name = e(current.name);
    if (action === 'classify') {
      return dialog('Edit classification', `<p>${name} · ${e(type(current, data))}</p>` +
        classificationFields(data, current, value) + '<p>Your classification takes priority after Sync. Review changes to the dossier and its relationships before saving.</p>',
      (current.assigned ? button('restore', current.manual ? 'Restore original' : 'Restore Aurora') : '') +
        button('preview', 'Preview changes', '', 'button-primary'));
    }
    if (action === 'rename') {
      return dialog('Rename entry', nameField(current) + (current.manual ? '' :
        '<p>Leave the name blank to use the original name at the next refresh.</p>'), button('saveName', 'Save name', '', 'button-primary'));
    }
    if (action === 'remove') {
      return dialog('Delete entry?', `<p>Delete ${name}, its lore and its links? Delete any reports and artwork in this dossier first. Linked dossiers remain intact.</p>`,
        confirm('Delete entry', true), { ...input, action, confirmDeletion: true });
    }
    if (action === 'link' || action === 'unlink') {
      const targetId = action === 'link' ? find('target').value : value;
      const target = byId.get(targetId);
      if (!target) return;
      const verb = action === 'link' ? 'Link' : 'Unlink';
      return dialog(`${verb} dossiers?`, `<p>${verb} ${name} and ${e(target.name)}? This updates both dossiers and the context used for new reports. Saved reports and artwork stay unchanged.</p>`,
        confirm(verb, action === 'unlink'), { ...input, action, targetId });
    }
    if (action === 'portrait') {
      const photo = imageUrl(current.portrait) || imageUrl(current.flag);
      return dialog(current.name, `<img class="xe-enlarged" src="${photo}" alt="${name}">`);
    }
    const topic = value;
    const note = current.lore[topic];
    if (action === 'write') {
      return dialog(topic, `<label class="form-field"><span>Player lore · ${name}</span>
        <textarea maxlength="12000" rows="10" data-xe-text autofocus>${e(note?.text)}</textarea></label>
        <p>${current.topics.includes(topic) ? 'Use this account in future reports and artwork.' :
          'This chapter will remain archived under the current classification.'}</p>`, confirm('Save chapter'), { ...input, topic, action: 'saveLore' });
    }
    if (action === 'deleteLore') {
      return dialog('Delete chapter?', `<p>Permanently remove “${e(topic)}” from ${name}? Existing reports and artwork will keep their original content.</p>`,
        confirm('Delete chapter', true), { ...input, topic, action, confirmDeletion: true });
    }
    if (action === 'local' || action === 'openai') {
      const online = action === 'openai';
      const provider = online ? `OpenAI · ${e(data.providers.openai.textModel)}` : 'Local generation';
      return dialog(topic, `<p>${name} · ${provider}</p>
        ${note ? '<p>This replaces the current chapter, including any edits. Existing reports and artwork stay unchanged.</p>' : ''}
        <p>${online ? 'GEA sends the evidence and lore for this chapter to OpenAI and uses API credits.' :
          'This runs on your computer and uses no API credits.'}</p>`,
      confirm(note ? 'Replace chapter' : 'Generate chapter'), { ...input, topic, provider: action });
    }
  }

  async function submit(input) {
    if (busy || !input) return;
    const token = version;
    const box = find('dialog');
    const working = box.open ? box : root;
    const status = box.open ? find('error') : find('message');
    busy = true;
    working.inert = true;
    status.textContent = input.provider ? 'Writing chapter…' : input.action === 'check' ? 'Checking relationships…' : 'Checking changes…';
    try {
      const result = await request(input.provider ? 'generateXenoLore' : 'updateXenology', input);
      if (token !== version) return;
      working.inert = false;
      if (input.action === 'preview') {
        const restore = !input.classification;
        const [change, ...effects] = result.summary;
        return dialog('Review reclassification', `<p>${e(current.name)}</p><p class="xe-change">${e(change)}</p>
          <ul>${effects.map(item => `<li>${e(item)}</li>`).join('')}</ul>
          <p>This only changes GEA. Saved reports and artwork remain intact.</p>`,
        button('confirm', restore ? 'Restore original' : 'Confirm reclassification', '', 'button-primary'),
        { ...input, action: restore ? 'restore' : 'assign', token: result.token });
      }
      if (box.open) box.close();
      pending = null;
      if (input.action === 'create') state = { ...fresh(), selected: result.entryId };
      else if (input.action === 'remove') state = fresh();
      else if (input.action !== 'check') {
        const updated = result.entries.find(item => item.id === state.selected);
        if (updated && state.group !== 'overview') state.group = groupFor(updated, result);
        state.query = state.filter = '';
      }
      draw(result, result.message || (input.action === 'check' ? 'Relationships checked.' : 'Dossier updated.'));
      const chapter = current && input.topic ? [...new Set([...Object.keys(current.lore), ...current.topics])].indexOf(input.topic) : -1;
      const focus = chapter >= 0 ? root.querySelector(`[data-xe-chapter="${chapter}"]`) : find('detail').querySelector('h2');
      focus?.focus();
    } catch (error) {
      if (token !== version) return;
      if (box.open) status.textContent = message(error);
      else {
        status.textContent = '';
        dialog('Could not update the register', `<p role="alert">${e(message(error))}</p>`);
      }
    } finally {
      if (token === version) working.inert = busy = false;
    }
  }

  function submitClass(action) {
    const classification = action === 'restore' ? '' : find('class').value;
    const customLabel = classification === 'custom' ? find('custom').value.trim() : '';
    if (classification === 'custom' && !customLabel) {
      find('error').textContent = 'Enter a custom classification.';
      return find('custom').focus();
    }
    if (action === 'add') {
      const name = find('name').value.trim();
      if (!name) {
        find('error').textContent = 'Give this entry a name.';
        return find('name').focus();
      }
      return submit({ action: 'create', name, classification, customLabel });
    }
    return submit({ action: 'preview', entryId: current.id, version: current.version, classification, customLabel });
  }

  function filter({ target }) {
    if (busy) return;
    if (target.matches('[data-xe-class]')) {
      find('custom-wrap').hidden = target.value !== 'custom';
      return;
    }
    if (target.matches('[data-xe-query]')) state.query = target.value;
    else if (target.matches('[data-xe-filter]')) state.filter = target.value;
    else return;
    state.selected = null;
    state.offset = 0;
    state.panel = 'intelligence';
    count = 30;
    show();
  }

  function click(event) {
    const button = event.target.closest('button[data-xe-act]');
    if (!button || busy) return;
    const { xeAct: action, xeValue: value } = button.dataset;
    switch (action) {
      case 'retry': return load();
      case 'group':
      case 'related':
      case 'clear':
      case 'review':
        state = { ...fresh(), group: action === 'group' ? value : action === 'clear' ? state.group : 'overview',
          filter: action === 'review' ? 'review' : '', selected: action === 'related' ? value : null };
        count = 30;
        draw(data);
        if (action === 'related') find('detail').querySelector('h2')?.focus();
        else find('query').focus();
        return;
      case 'step':
        state.offset = Math.max(0, state.offset + Number(value) * pageSize);
        state.selected = null;
        state.panel = 'intelligence';
        count = 30;
        show();
        return find('list').querySelector('[aria-pressed="true"]')?.focus();
      case 'parent': {
        const id = current.id;
        state.selected = current.parentId;
        state.panel = 'intelligence';
        count = 30;
        show();
        const rows = cardRows();
        const source = rows[state.sourceRow];
        const row = source?.dataset.xeValue === id ? source : rows.find(el => el.dataset.xeValue === id);
        if (row) row.closest('details').open = true;
        return (row || find('detail').querySelector('h2'))?.focus();
      }
      case 'card':
      case 'select':
        if (action === 'card') {
          if (data.cardById.get(value)?.parentId !== current?.id) return;
          // A class, its notes and its summary can all open the same card.
          state.sourceRow = cardRows().indexOf(button);
        }
        if (state.selected === value) return find('detail').querySelector('h2')?.focus();
        state.selected = value;
        state.panel = 'intelligence';
        count = 30;
        return show(true);
      case 'panel':
        if (value === state.panel || (current?.parentId && !Object.hasOwn(cardPanels, value))) return;
        state.panel = value;
        detail();
        return find('detail').querySelector('.xe-subnav [aria-pressed="true"]')?.focus();
      case 'older':
        count += 30;
        detail();
        return;
      case 'system': return onOpenSystem(...JSON.parse(value));
      case 'dossier': return onOpenDossier(...JSON.parse(value), null);
      case 'archaeology': return onOpenSection('archaeology');
      case 'close':
        pending = null;
        return find('dialog').close();
      case 'check': return submit({ action: 'check' });
      case 'saveName': return submit({ action: 'rename', entryId: current.id, version: current.version, name: find('name').value.trim() });
      case 'confirm':
        if (!pending || !find('dialog').open) return;
        if (pending.action !== 'saveLore') return submit(pending);
        if (!find('text').value.trim()) {
          find('error').textContent = 'Enter some text to save this chapter.';
          return find('text').focus();
        }
        return submit({ ...pending, text: find('text').value.trim() });
      case 'add':
      case 'preview':
      case 'restore':
        return submitClass(action);
      default: return edit(action, value);
    }
  }

  function unmount() {
    listeners?.abort();
    version++;
    closeReports();
    if (root) root.inert = false;
    busy = false;
    root = key = data = current = pending = byId = index = reportId = null;
  }

  return {
    mount(container, { revision, campaignKey, entryId, reportId: targetReport }) {
      const next = JSON.stringify([campaignKey, revision]);
      if (container === root && key === next && !entryId) return;
      unmount();
      if (campaignKey !== campaign || entryId) {
        state = fresh();
        count = 30;
      }
      if (entryId) state.selected = entryId;
      if (entryId && targetReport) {
        state.panel = 'reports';
        reportId = targetReport;
      }
      root = container;
      campaign = campaignKey;
      key = next;
      listeners = new AbortController();
      const { signal } = listeners;
      root.addEventListener('click', click, { signal });
      root.addEventListener('input', filter, { signal });
      root.addEventListener('cancel', event => {
        if (busy && event.target.matches('[data-xe-dialog]')) event.preventDefault();
      }, { capture: true, signal });
      void load();
    },
    unmount,
  };
}
