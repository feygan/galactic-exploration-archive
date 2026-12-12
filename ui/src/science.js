import { escapeText as e, icon } from './views.js';
import { briefing, metrics, openPages } from './group-overviews.js';

const group = {
  title: 'Science', icon: 'science', brief: 'Research briefing',
  pages: [
    ['terraforming', 'Terraforming', 'Plan an atmosphere, workforce and final terrain.'],
    ['archaeology', 'Archaeology', 'Trace civilisations across ruins and recovered fragments.'],
    ['xenotechnology', 'Xenotechnology', 'Follow ancient constructs from discovery to activation.'],
  ],
};
const registers = {
  science: {
    key: 'biospheres', title: 'Biosphere field guide', icon: 'biosphere', filter: 'Biochemistry',
    hint: 'Search worlds and organisms',
    empty: 'Generate an initial survey in a planetary dossier. New surveys with native organisms appear here. Existing ecological baselines stay unchanged.',
  },
  archaeology: {
    key: 'ruins', title: 'Archaeological sites', filter: 'Investigation stage',
    hint: 'Search sites, civilisations and fragments',
    empty: 'Your civilisation has no recorded sites yet. Complete geological surveys in Aurora, save the game and select Sync.',
  },
  xenotechnology: {
    key: 'constructs', title: 'Construct register', filter: 'Construct status',
    hint: 'Search constructs, worlds and research',
    empty: 'No ancient constructs have been recorded. Save in Aurora and select Sync after a discovery.',
  },
};
const labels = {
  discovered: 'Discovered', identified: 'Identified', recovering: 'Recovery underway',
  completed: 'Recovery complete', dormant: 'Dormant', active: 'Active', unknown: 'Unconfirmed',
};
const loreFields = {
  motif: 'Design and symbols', culture: 'Society', technology: 'Technology', physiology: 'Physiology',
  custom: 'Daily life', industry: 'Industry', history: 'History', legacy: 'Legacy', form: 'Physical form',
  detail: 'Field observations', interpretation: 'Interpretation', test: 'Investigation',
};
const notesFor = item => item.stage === 'active' ? { ...loreFields, response: 'Activation' } : loreFields;
const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const pageSize = 8;

function date(value) {
  const day = String(value ?? '').match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  const parsed = new Date(day);
  return Number.isFinite(parsed.getTime()) ? calendar.format(parsed) : '';
}
const location = item => item.bodyName || `Body ${item.bodyId}`;
const identity = item => JSON.stringify([item.systemId, item.bodyId, item.constructId]);
const builders = item => item.civilisationKey || item.civilisation;
const latest = item => item.lastProgress || item.gameDate || item.firstSeen || '';
const chronological = (a, b) => String(latest(b)).localeCompare(String(latest(a))) ||
  location(a).localeCompare(location(b), 'en-GB', { numeric: true });
const stage = item => item.chemistry || labels[item.stage] || labels.unknown;

function summary(item) {
  if (item.chemistry) return item.complexity;
  if (item.kind === 'construct') return item.lore?.designation || 'Ancient construct';
  return item.civilisation || item.description || 'Unidentified site';
}

function thumbnail(item, index, attributes = '') {
  return `<button type="button" class="sci-entry" data-sci-index="${index}" ${attributes}>
    <span class="sci-line"><strong>${e(location(item))}</strong><small>${e(stage(item))}</small></span>
    <span>${e([item.systemName, summary(item)].filter(Boolean).join(' · '))}</span>
    ${item.fragments?.length ? `<small>${icon('reports', 13)} ${item.fragments.length} recovered fragment${item.fragments.length === 1 ? '' : 's'}</small>` : ''}
  </button>`;
}

function headline(data) {
  const ruins = data.ruins;
  const constructs = data.constructs;
  const active = constructs.filter(item => item.stage === 'active' && item.present !== false).length;
  const names = new Set(ruins.map(builders).filter(Boolean));
  const sites = [...ruins, ...constructs].sort(chronological);
  const focus = sites.find(site => site.present !== false || site.stage === 'completed');
  const life = data.biospheres[0];
  let text = 'Survey a world in System Explorer to build its natural history. Save in Aurora and select Sync to bring back evidence of ruins and ancient constructs.';
  if (focus) {
    const progress = focus.timeline?.at(-1)?.text || stage(focus);
    text = `${location(focus)} · ${progress}`;
  }
  if (life) {
    const subject = life.organisms?.find(o => o.role === 'Apex predator' || o.role === 'Colonial grazer') || life.organisms?.[0];
    const observation = subject ? `The ${subject.name} measures ${subject.size} and has ${subject.appearance}.` : '';
    text = [focus && text, `The field guide proposes ${life.chemistry.toLowerCase()} chemistry on ${location(life)}.`, observation]
      .filter(Boolean).join(' ');
  }
  const recovered = sites.reduce((n, site) => n + (site.fragments?.length || 0), 0);
  const stats = [
    { label: 'Living worlds', value: data.biospheres.length, detail: 'In the field guide' },
    { label: 'Ruin sites', value: ruins.length, detail: `${names.size} identified civilisation${names.size === 1 ? '' : 's'}` },
    { label: 'Ancient constructs', value: constructs.length, detail: `${active} confirmed active` },
    { label: 'Recovered fragments', value: recovered, detail: 'In the two registers' },
  ];
  const highlights = ['archaeology', 'xenotechnology'].map(page => {
    const { key, title } = registers[page];
    if (!data[key].length) return '';
    return `<section class="widget sci-highlights">
      <div class="widget-header">${icon(page, 18)}<h2>${title} · Latest progress</h2></div>
      ${data[key].slice(0, 3).map((item, i) => thumbnail(item, i, `data-sci-page="${page}"`)).join('')}
    </section>`;
  }).join('');
  return `${briefing(group, data, { text })}${metrics(stats)}${openPages(group)}
    ${highlights ? `<div class="sci-highlights-grid">${highlights}</div>` : ''}`;
}

function facts(rows) {
  return `<dl class="sci-facts">${rows.filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([label, value]) => `<div><dt>${label}</dt><dd>${e(value)}</dd></div>`).join('')}</dl>`;
}

function fieldGuide(item) {
  return `${facts([['Biochemistry', item.chemistry], ['Complexity', item.complexity],
    ['Habitat', item.habitat], ['Initial survey', date(item.initialDate || item.gameDate)]])}
    <section class="sci-notes"><h3>Natural history <small>Archive lore</small></h3>
      <p>${e(item.naturalHistory)}</p>
      ${(item.organisms || []).map(o => `<article class="sci-organism">
        <h4>${e(o.name)}</h4><small>${e([o.role, o.size].filter(Boolean).join(' · '))}</small>
        <p>It has ${e(o.appearance)}. ${e(o.behaviour)}</p>
      </article>`).join('')}
    </section>`;
}

function siteRecord(site, items) {
  const ruin = site.kind === 'ruin';
  const absent = site.present === false && site.stage !== 'completed';
  const fields = [['First recorded', date(site.firstSeen)], ['Last progress', date(site.lastProgress)]];
  if (ruin) fields.push(['Site', site.description], ['Civilisation', site.civilisation || 'Unidentified'],
    ['Technological era', site.civilisationTechLevel], ['Remaining sites', site.remainingRecoverySites]);
  else if (site.stage === 'active') fields.push(['Research field', site.researchField || 'Unrecorded'],
    ['Research bonus', Number.isFinite(site.researchBonusPercent) ? `${site.researchBonusPercent}%` : 'Unrecorded']);
  const related = ruin && site.civilisation ? items.map((candidate, i) => {
    if (candidate === site || builders(candidate) !== builders(site)) return '';
    return `<button type="button" class="button" data-sci-related="${i}">${e(location(candidate))} · ${e(candidate.systemName)} ${icon('arrow', 14)}</button>`;
  }).join('') : '';
  const lore = [['Site appearance', site.appearance], ...Object.entries(notesFor(site)).map(([key, label]) => [label, site.lore?.[key]])]
    .filter(([, value]) => value);
  return `${absent ? '<p class="sci-caution">Absent from the current record. The last known evidence is preserved below.</p>' : ''}
    ${facts(fields)}
    ${!ruin && site.stage !== 'active' ? '<p class="field-note">Research details remain sealed until Aurora confirms activation.</p>' : ''}
    ${site.timeline?.length ? `<section><h3>Discovery history</h3><ol class="sci-log">
      ${site.timeline.map(item => `<li><time>${date(item.date)}</time><span>${e(item.text)}</span></li>`).join('')}
    </ol></section>` : ''}
    ${related ? `<section><h3>Other sites of ${e(site.civilisation)}</h3><div class="sci-actions">${related}</div></section>` : ''}
    ${lore.length ? `<section class="sci-notes"><h3>${ruin ? 'Archaeological interpretation' : 'Expedition notes'} <small>Archive lore</small></h3>
      ${lore.map(([label, value]) => `<p><strong>${label}</strong> ${e(value)}</p>`).join('')}</section>` : ''}
    ${site.fragments?.length ? `<section><h3>Recovered fragments <small>Archive lore</small></h3>
      ${site.fragments.map(item => `<article class="sci-fragment">
        <small>${date(item.date)}</small><h4>${e(item.title)}</h4><p>${e(item.text)}</p>
      </article>`).join('')}</section>` : ''}`;
}

function detail(page, item, items) {
  return `<header>
    <div class="sci-line"><small>${e(item.systemName)}</small><span class="sci-stage">${e(stage(item))}</span></div>
    <h2 tabindex="-1">${e(location(item))}</h2>
    ${item.kind === 'construct' ? `<p>${e(summary(item))}</p>` : ''}
    <div class="sci-actions">
      <button type="button" class="button" data-sci-dossier>${icon('reports', 16)}Planetary dossier</button>
      <button type="button" class="button button-text" data-sci-system>${icon('system', 16)}System Explorer</button>
    </div>
  </header>
  ${page === 'science' ? fieldGuide(item) : siteRecord(item, items)}`;
}

function searchText(item) {
  return [location(item), item.systemName, summary(item), stage(item), item.habitat, item.naturalHistory,
    item.description, item.appearance, item.civilisationTechLevel,
    item.stage === 'active' ? item.researchField : '', date(latest(item)),
    ...Object.keys(notesFor(item)).map(key => item.lore?.[key]),
    ...(item.timeline || []).map(t => t.text), ...(item.fragments || []).map(f => `${f.title} ${f.text}`),
    ...(item.organisms || []).map(o => `${o.name} ${o.role} ${o.size} ${o.appearance} ${o.behaviour}`)]
    .join(' ').toLocaleLowerCase();
}

function register(page, items, state) {
  const { title, icon: name, filter, hint, empty } = registers[page];
  const choices = [...new Set(items.map(stage))].sort();
  if (!choices.includes(state.filter)) state.filter = '';
  return `<section class="sci-register" aria-label="${title}">
    <div class="sci-heading">
      <div class="widget-header">${icon(name || page, 20)}<h2>${title}</h2></div>
      ${page !== 'science' ? `<button type="button" class="button button-text" data-group-page="science">${icon('back', 16)}Science</button>` : ''}
    </div>
    ${items.length ? `<div class="sci-controls">
      <label class="form-field"><span>Search</span><input type="search" data-sci-search placeholder="${hint}" value="${e(state.query)}"></label>
      <label class="form-field"><span>${filter}</span><select data-sci-filter><option value="">All</option>
        ${choices.map(name => `<option value="${e(name)}" ${state.filter === name ? 'selected' : ''}>${e(name)}</option>`).join('')}
      </select></label>
      <button type="button" class="button" data-sci-reset>Clear filters</button>
    </div>
    <div class="sci-layout">
      <div><p class="field-note" role="status" data-sci-count></p><div data-sci-results></div></div>
      <article class="widget sci-reader" data-sci-detail></article>
    </div>` : `<div class="widget sci-blank"><p>${empty}</p>
      <button type="button" class="button" data-group-page="system">${icon('system', 16)}System Explorer</button></div>`}
  </section>`;
}

const fresh = () => ({ query: '', filter: '', selected: null, offset: 0 });

export function createScienceView({ request, onOpenSection, onOpenDossier, onOpenSystem }) {
  let root, page, key, campaign, data, state, items, index, current, listeners;
  let version = 0;
  const memory = new Map();
  const find = selector => root?.querySelector(selector);

  function showPage(focus = false) {
    const needle = state.query.trim().toLocaleLowerCase();
    const matching = index.filter(entry => (!state.filter || stage(entry.item) === state.filter) && entry.text.includes(needle));
    const position = matching.findIndex(entry => identity(entry.item) === state.selected);
    if (position >= 0) state.offset = Math.floor(position / pageSize) * pageSize;
    else if (state.offset >= matching.length) state.offset = 0;
    const visible = matching.slice(state.offset, state.offset + pageSize);
    current = (matching[position] || visible[0])?.item;
    state.selected = current ? identity(current) : null;
    find('[data-sci-count]').textContent = matching.length
      ? `${state.offset + 1}–${state.offset + visible.length} of ${matching.length}` : 'No matching records. Try another search or clear the filters.';
    find('[data-sci-results]').innerHTML = visible.map(({ item, i }) =>
      thumbnail(item, i, `aria-pressed="${item === current}"`)).join('') +
      (matching.length > pageSize ? `<div class="sci-actions">
        <button type="button" class="button" data-sci-step="-1" ${state.offset === 0 ? 'disabled' : ''}>Previous</button>
        <button type="button" class="button" data-sci-step="1" ${state.offset + pageSize >= matching.length ? 'disabled' : ''}>Next</button>
      </div>` : '');
    const reader = find('[data-sci-detail]');
    reader.hidden = !current;
    reader.innerHTML = current ? detail(page, current, items) : '';
    if (focus && current) reader.querySelector('h2').focus();
  }

  function draw() {
    items = data[registers[page].key];
    const note = data.syncRequired
      ? '<p class="sci-caution" role="status">Save in Aurora and select Sync to start tracking scientific discoveries for this campaign.</p>' : '';
    root.innerHTML = `<div class="group-overview group-overview-science sci-${page}">
      ${note}${page === 'science' ? headline(data) : ''}${register(page, items, state)}
    </div>`;
    index = items.map((item, i) => ({ i, item, text: searchText(item) }));
    if (items.length) showPage();
  }

  async function load() {
    const token = ++version;
    root.innerHTML = '<p class="widget" role="status">Reading the science records.</p>';
    try {
      const result = await request('science', {});
      if (token !== version) return;
      data = { ...result };
      for (const { key } of Object.values(registers)) data[key] = [...(result[key] || [])].sort(chronological);
      draw();
    } catch (error) {
      if (token !== version) return;
      const message = error?.message?.replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
      root.innerHTML = `<section class="widget sci-blank" role="alert">
        <p>${e(message || 'The Archive could not read the science records.')}</p>
        <button type="button" class="button" data-sci-retry>Try again</button></section>`;
    }
  }

  function applyFilter(event) {
    if (event.target.matches('[data-sci-search]')) state.query = event.target.value;
    else if (event.target.matches('[data-sci-filter]')) state.filter = event.target.value;
    else return;
    state.selected = null;
    state.offset = 0;
    showPage();
  }

  function click(event) {
    const button = event.target.closest('button');
    if (!button) return;
    const d = button.dataset;
    if (d.sciRetry != null) return void load();
    if (d.groupPage) return onOpenSection(d.groupPage);
    if (d.sciDossier != null) return onOpenDossier(current.systemId, current.bodyId, current.reportId ?? null);
    if (d.sciSystem != null) return onOpenSystem(current.systemId, current.bodyId);
    if (d.sciPage) {
      const item = data[registers[d.sciPage].key][Number(d.sciIndex)];
      memory.set(d.sciPage, { ...fresh(), selected: identity(item) });
      return onOpenSection(d.sciPage);
    }
    if (d.sciStep) {
      state.offset = Math.max(0, state.offset + Number(d.sciStep) * pageSize);
      state.selected = null;
      showPage();
      find('[aria-pressed="true"]')?.focus();
    } else if (d.sciIndex != null) {
      state.selected = identity(items[Number(d.sciIndex)]);
      showPage(true);
    } else if (d.sciReset != null || d.sciRelated != null) {
      Object.assign(state, fresh());
      find('[data-sci-search]').value = '';
      find('[data-sci-filter]').value = '';
      if (d.sciRelated != null) state.selected = identity(items[Number(d.sciRelated)]);
      showPage(d.sciRelated != null);
      if (d.sciReset != null) find('[data-sci-search]').focus();
    }
  }

  function unmount() {
    listeners?.abort();
    version++;
    root = key = data = items = index = current = null;
  }

  return {
    mount(container, { group, revision, campaignKey }) {
      const next = JSON.stringify([campaignKey, revision, group]);
      if (root === container && key === next) return;
      unmount();
      if (campaign !== campaignKey) memory.clear();
      campaign = campaignKey;
      page = group;
      key = next;
      root = container;
      state = memory.get(page) || fresh();
      memory.set(page, state);
      listeners = new AbortController();
      root.addEventListener('click', click, { signal: listeners.signal });
      root.addEventListener('input', applyFilter, { signal: listeners.signal });
      void load();
    },
    unmount,
  };
}
