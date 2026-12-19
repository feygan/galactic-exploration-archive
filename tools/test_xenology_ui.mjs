// Run with node --test tools/test_xenology_ui.mjs (Node 22.7 or later).
import test from 'node:test';
import assert from 'node:assert/strict';
import { createXenologyView } from '../ui/src/xenology.js';

const subject = {
  name: 'Arden <script>', id: 'race:1', kind: 'race', classification: 'minor', automatic: 'minor',
  classificationLabel: 'Minor NPR', links: ['species:8'], version: 'a',
  sections: [{ title: 'Known colonies', rows: [{ label: 'Sol', value: 'Vesta', status: 'Outdated', systemId: 9, bodyId: 8 }] }],
  timeline: [{ date: '2190-07-01', text: 'First contact' }],
  topics: ['Language', 'Architecture'],
  lore: { Language: { text: 'Three alphabets', date: '2191-01-01', source: 'Player defined' } },
  portrait: 'file:///secret/path.jpg', flag: 'data:image/jpeg;base64,YWJj',
};
const species = {
  name: 'Boreal', id: 'species:8', kind: 'species', classification: 'species',
  classificationLabel: 'Species', links: ['race:1'], version: 'b',
};
const data = {
  gameDate: '2192-01-01', civilisation: 'Empire', entries: [subject, species],
  classes: { minor: 'Minor NPR', species: 'Species', swarm: 'Star Swarm', custom: 'Custom' },
  groups: { minor: 'civilisations', species: 'species', swarm: 'special', custom: 'special' },
  providers: { openai: { available: true, textModel: 'test-model' } },
};
const contact = {
  name: 'Aliens #17', id: 'race:17', kind: 'race', classification: 'unknown', automatic: 'unknown',
  classificationLabel: 'Unidentified contact', version: 'original',
  assessment: {
    status: 'Highly probable', candidate: 'swarm', label: 'Star Swarm',
    reasons: ['Translation is impossible.', 'Several classes use hive names.'],
    limits: ['No known species.'], alternatives: ['Invaders'],
  },
};

function fixture(catalogue = data, update = () => data) {
  const calls = [];
  const ui = createXenologyView({
    request: async (operation, input) => {
      if (operation === 'xenology') return typeof catalogue === 'function' ? catalogue() : catalogue;
      calls.push([operation, input]);
      return update(input, operation);
    },
    onOpenSystem: (...args) => calls.push(['system', ...args]),
    onOpenDossier: (...args) => calls.push(['dossier', ...args]),
    onOpenSection: name => calls.push(['page', name]),
  });
  const handlers = {};
  const nodes = new Map();
  function node(selector) {
    if (selector === '.xr-picture img') return null;
    if (!nodes.has(selector)) nodes.set(selector, {
      innerHTML: '', value: '', focus() { this.focused = true; }, close() { this.open = false; },
      matches: expr => selector === expr, querySelector: node, showModal() { this.open = true; },
      addEventListener() {}, setAttribute() {}, removeAttribute() {}, querySelectorAll: () => [],
    });
    return nodes.get(selector);
  }
  const root = { addEventListener(name, fn) { handlers[name] = fn; }, querySelector: node };
  const slot = name => node(`[data-xe-${name}]`);
  return {
    root, slot, calls,
    mount(options = {}) {
      ui.mount(root, { campaignKey: 'main', ...options });
      return new Promise(resolve => setImmediate(resolve));
    },
    click(xeAct, xeValue, button = { dataset: { xeAct, xeValue } }) {
      return handlers.click({ target: { closest: () => button } });
    },
    change(name, value) {
      slot(name).value = value;
      handlers.input({ target: slot(name) });
    },
  };
}

test('Xenology separates observations and interpretations, escapes text and never uses file URLs', async () => {
  const ui = fixture();
  await ui.mount();
  assert.match(ui.root.innerHTML, /Contact register/);
  const detail = ui.slot('detail');
  assert.match(detail.innerHTML, /Arden &lt;script&gt;/);
  assert.match(detail.innerHTML, /data:image\/jpeg/);
  assert.match(detail.innerHTML, /Outdated/);
  assert.doesNotMatch(detail.innerHTML, /file:|<script>|Three alphabets/);
  ui.click('system', '[9,8]');
  ui.click('dossier', '[9,8]');
  assert.deepEqual(ui.calls, [['system', 9, 8], ['dossier', 9, 8, null]]);
  ui.click('panel', 'history');
  assert.match(detail.innerHTML, /First contact/);
  ui.click('panel', 'links');
  assert.match(detail.innerHTML, /Boreal/);
  ui.click('related', 'species:8');
  assert.match(detail.innerHTML, /Boreal/);
  ui.click('panel', 'links');
  ui.click('unlink', 'race:1');
  assert.equal(ui.calls.length, 2);
  await ui.click('confirm');
  assert.deepEqual(ui.calls.at(-1), ['updateXenology', { entryId: 'species:8', version: 'b', action: 'unlink', targetId: 'race:1' }]);
});

test('Xenology search covers all pages and is scoped to the selected campaign', async () => {
  const more = Array.from({ length: 12 }, (_, i) => ({ ...species, id: 's' + i, name: 'Creature ' + i }));
  const ui = fixture({ ...data, entries: [...data.entries, ...more] });
  await ui.mount();
  ui.click('step', '1');
  assert.equal(ui.slot('count').textContent, '9–14 of 14');
  ui.change('query', 'alphaBETS');
  assert.equal(ui.slot('count').textContent, '1–1 of 1');
  ui.click('panel', 'lore');
  assert.match(ui.slot('detail').innerHTML, /Three alphabets/);
  ui.change('query', 'secret');
  assert.match(ui.slot('detail').innerHTML, /No matching dossiers/);
  ui.click('group', 'species');
  assert.equal(ui.slot('count').textContent, '1–8 of 13');
  await ui.mount({ campaignKey: 'different' });
  assert.equal(ui.slot('count').textContent, '1–8 of 14');
  await ui.mount({ entryId: 's11' });
  assert.match(ui.slot('detail').innerHTML, /Creature 11/);
});

test('An assessment keeps a contact in its register until the player previews and confirms the proposed identity', async () => {
  const catalogue = { ...data, entries: [contact], classes: { ...data.classes, unknown: 'Unidentified contact' } };
  const changed = { ...contact, assigned: true, classification: 'swarm', classificationLabel: 'Star Swarm',
    version: 'assigned', assessment: { status: 'Player confirmed', candidate: 'swarm', label: 'Star Swarm',
      reasons: ['You selected this classification.'] } };
  const ui = fixture(catalogue, input => {
    if (input.action === 'preview') return { token: 'reviewed', summary: ['Unidentified contact → Star Swarm'] };
    if (input.action === 'assign') return { ...catalogue, entries: [changed] };
    return catalogue;
  });
  await ui.mount();
  ui.click('group', 'special');
  assert.equal(ui.slot('count').textContent, 'No results');
  ui.click('group', 'unidentified');
  ui.change('filter', 'tentative');
  const detail = ui.slot('detail');
  const box = ui.slot('dialog');
  assert.match(ui.slot('list').innerHTML, /Unidentified contact[\s\S]*Highly probable · Star Swarm/);
  assert.match(detail.innerHTML, /Intelligence assessment[\s\S]*Highly probable · Star Swarm/);
  assert.match(detail.innerHTML, /Evidence[\s\S]*impossible[\s\S]*hive names/);
  assert.match(detail.innerHTML, /Limitations[\s\S]*No known species/);
  assert.match(detail.innerHTML, /Other possibilities[\s\S]*Invaders/);
  assert.match(detail.innerHTML, /data-xe-act="classify" data-xe-value="swarm"[^>]*>[\s\S]*Review as Star Swarm/);
  ui.click('classify');
  assert.match(box.innerHTML, /value="unknown" selected/);
  ui.click('close');
  ui.click('classify', 'swarm');
  assert.match(box.innerHTML, /value="swarm" selected/);
  assert.deepEqual(ui.calls, []);
  ui.change('class', 'swarm');
  await ui.click('preview');
  assert.equal(ui.calls[0][1].action, 'preview');
  assert.match(detail.innerHTML, /Highly probable/);
  await ui.click('confirm');
  assert.deepEqual(ui.calls[1][1], { action: 'assign', entryId: contact.id, version: 'original',
    classification: 'swarm', customLabel: '', token: 'reviewed' });
  assert.match(detail.innerHTML, /Player confirmed · Star Swarm/);
  assert.doesNotMatch(detail.innerHTML, /Review as|Highly probable/);
  ui.click('classify');
  await ui.click('restore');
  await ui.click('confirm');
  assert.equal(ui.calls.at(-1)[1].action, 'restore');
  assert.match(detail.innerHTML, /Highly probable · Star Swarm/);
});

test('The tentative filter covers all three grades and search includes visible assessment fields only', async () => {
  const statuses = ['Unidentified', 'Suspected', 'Probable', 'Highly probable', 'Confirmed', 'Player confirmed'];
  const entries = statuses.map((status, i) => ({
    ...contact, id: 'race:' + (100 + i), name: 'Contact ' + i,
    assessment: i === 0 ? { status, label: '', alternatives: ['Precursors', 'Ancients'] } :
      { ...contact.assessment, status, candidate: 'internal-code' },
  }));
  const ui = fixture({ ...data, entries: [...entries, subject, species] });
  await ui.mount();
  assert.match(ui.root.innerHTML, /Tentative identifications/);
  ui.change('filter', 'tentative');
  assert.equal(ui.slot('count').textContent, '1–3 of 3');
  assert.match(ui.slot('list').innerHTML, /Suspected[\s\S]*Probable[\s\S]*Highly probable/);
  assert.doesNotMatch(ui.slot('detail').innerHTML, /Review as/);
  for (const query of ['hive names', 'known species', 'Invaders', 'Star Swarm']) {
    ui.change('query', query);
    assert.equal(ui.slot('count').textContent, '1–3 of 3');
  }
  ui.change('query', 'internal-code');
  assert.equal(ui.slot('count').textContent, 'No results');
  ui.change('query', 'HIGHLY PROBABLE');
  assert.equal(ui.slot('count').textContent, '1–1 of 1');
  ui.click('clear');
  ui.change('query', 'Ancients');
  assert.equal(ui.slot('count').textContent, '1–1 of 1');
  assert.match(ui.slot('detail').innerHTML, /Unidentified<\/span>[\s\S]*Precursors[\s\S]*Ancients/);
  ui.change('query', 'player confirmed');
  assert.equal(ui.slot('count').textContent, '1–1 of 1');
  ui.change('query', 'Boreal');
  assert.doesNotMatch(ui.slot('detail').innerHTML, /Intelligence assessment/);
});

test('Names and evidence in assessments are escaped while older contacts still open without an assessment', async () => {
  const entry = { ...contact, assessment: { ...contact.assessment, label: '<script>',
    reasons: ['<img>', 'A & B'], limits: ['<svg>'], alternatives: ['<i>'] } };
  const ui = fixture({ ...data, entries: [entry, subject] });
  await ui.mount();
  const detail = ui.slot('detail');
  assert.match(detail.innerHTML, /&lt;script&gt;[\s\S]*&lt;img&gt;[\s\S]*A &amp; B[\s\S]*&lt;svg&gt;[\s\S]*&lt;i&gt;/);
  assert.doesNotMatch(detail.innerHTML + ui.slot('list').innerHTML, /<script>|<img>|<svg>|<i>/);
  ui.click('select', subject.id);
  assert.doesNotMatch(detail.innerHTML, /Intelligence assessment/);
});

const observed = {
  ...contact, timeline: [
    { date: '2192-05-06', text: 'Identification reconsidered', kind: 'assessment' },
    { date: '2191-03-02', text: 'Arrival in Perseus' },
  ],
  encounters: {
    count: 2, first: '2191-03-02', last: '2193-11-08', systems: ['A & B', 'Perseus'],
    summary: ['Recurring activity at <Rin>.'], history: [
      { date: '2193-11-08', text: 'Second sighting <script>' },
      { date: '2191-03-02', text: 'Arrival in Perseus' },
    ],
  },
  assessment: {
    ...contact.assessment, references: ['User assignment · Talon & Sky'], requirements: ['Compare <ships>.'],
    profiles: [
      { code: 'private-code', label: 'Star Swarm', score: 36, verdict: 'Strong evidence',
        support: ['Living hull', 'Similar classes'], against: ['Trade <agreement>'] },
      { code: 'other', label: 'Conventional civilisation', score: 0, verdict: 'Mixed',
        support: ['Civilian activity'], against: ['Incompatible communications'] },
      { code: 'raider', label: 'Aether Raiders', score: 0, verdict: 'Unknown', support: [], against: [] },
      { code: 'ancient', label: 'Ancients <test>', score: -15, verdict: 'Unlikely <img>', against: ['Movement'] },
    ],
  },
};

test('Profiles compare signed support points and distinguish balanced evidence from absent evidence', async () => {
  const ui = fixture({ ...data, entries: [observed, subject] });
  await ui.mount({ entryId: observed.id });
  const detail = ui.slot('detail');
  assert.match(detail.innerHTML, /Intelligence requirements[\s\S]*Compare &lt;ships&gt;/);
  assert.match(detail.innerHTML, /Behavioural profiles[\s\S]*4 compared/);
  assert.match(detail.innerHTML, /Strong evidence[\s\S]*\+36 pts[\s\S]*Evidence for[\s\S]*Living hull[\s\S]*Evidence against[\s\S]*Trade &lt;agreement&gt;/);
  assert.match(detail.innerHTML, /Mixed[\s\S]*0 pts[\s\S]*Civilian activity/);
  assert.match(detail.innerHTML, /Aether Raiders[\s\S]*No evidence for or against/);
  assert.match(detail.innerHTML, /Ancients &lt;test&gt;[\s\S]*Unlikely &lt;img&gt;[\s\S]*-15 pts/);
  assert.match(detail.innerHTML, /Reference contacts[\s\S]*Talon &amp; Sky/);
  assert.doesNotMatch(detail.innerHTML, /<img>|<test>|<agreement>|<ships>|<Rin>|private-code|36%/);
  assert.match(detail.innerHTML, /Review as Star Swarm/);
  ui.click('select', subject.id);
  assert.doesNotMatch(detail.innerHTML, /Behavioural profiles|Intelligence requirements|Encounter record/);
});

test('Profiles show signed category subtotals, separate balanced evidence and group unscored categories', async () => {
  const categories = [
    { label: 'Biology and identity', score: 0, support: [], against: [] },
    { label: 'Ships and technology', score: 8, support: ['+8 · Matched <array>'], against: [] },
    { label: 'Ground forces', score: -1, against: ['-1 · Infantry & vehicles'] },
    { label: 'Military behaviour', score: 0, support: ['+3 · First return'], against: ['-3 · Civilian transport'] },
    { label: 'Territory and economy', score: 0, support: [], against: [] },
    { label: 'History and encounters', score: 0, support: [], against: [] },
  ];
  const profile = {
    label: 'Aether Raiders', score: 7, verdict: 'Suspected', categories,
    support: categories.flatMap(c => c.support || []), against: categories.flatMap(c => c.against),
  };
  const entry = { ...contact, assessment: { ...contact.assessment, profiles: [profile] } };
  const ui = fixture({ ...data, entries: [entry, subject] });
  await ui.mount({ entryId: entry.id });
  const html = ui.slot('detail').innerHTML;
  assert.match(html, /Aether Raiders[\s\S]*\+7 pts[\s\S]*xe-breakdown/);
  assert.match(html, /Ships and technology.*?\+8 pts.*?\+8 · Matched &lt;array&gt;/s);
  assert.equal(html.match(/Matched/g).length, 1);
  assert.match(html, /Ground forces.*?-1 pt<.*?-1 · Infantry &amp; vehicles/s);
  assert.match(html, /Military behaviour.*?0 pts.*?\+3 · First return.*?-3 · Civilian transport/s);
  assert.match(html, /xe-unscored.*?0 pts.*?Biology and identity · Territory and economy · History and encounters/s);
  assert.doesNotMatch(html, /<array>|\+0 pts|\+-|7%/);
  ui.change('query', 'Biology and identity');
  assert.equal(ui.slot('count').textContent, 'No results');
  for (const term of ['Military behaviour', 'Infantry & vehicles']) {
    ui.change('query', term);
    assert.match(ui.slot('detail').innerHTML, /xe-profiles" open[\s\S]*xe-comparison" open/);
  }
});

test('Profiles with six empty categories display one neutral row and contribute no search terms', async () => {
  const profile = { label: 'Rakhas', score: 0, verdict: 'Insufficient evidence', support: [], against: [],
    categories: ['Biology', 'Ships', 'Ground forces', 'Military', 'Territory', 'History <script>']
      .map(label => ({ label, score: 0, support: [], against: [] })) };
  const entry = { ...contact, assessment: { ...contact.assessment, profiles: [profile] } };
  const ui = fixture({ ...data, entries: [entry] });
  await ui.mount();
  const html = ui.slot('detail').innerHTML;
  assert.equal(html.match(/xe-subtotal/g).length, 1);
  assert.match(html, /No scored evidence[\s\S]*History &lt;script&gt;/);
  assert.doesNotMatch(html, /<script>/);
  ui.change('query', 'Rakhas');
  assert.equal(ui.slot('count').textContent, 'No results');
});

test('Search opens relevant profile evidence and encounters, ignoring empty alternatives and internal identifiers', async () => {
  const ui = fixture({ ...data, entries: [observed, subject] });
  await ui.mount();
  const detail = ui.slot('detail');
  for (const query of ['Aether Raiders', 'private-code']) {
    ui.change('query', query);
    assert.equal(ui.slot('count').textContent, 'No results');
  }
  for (const query of ['Talon & Sky', 'Compare <ships>', 'A & B', 'recurring activity', '2193-11-08']) {
    ui.change('query', query);
    assert.equal(ui.slot('count').textContent, '1–1 of 1');
  }
  ui.change('query', 'trade <agreement>');
  assert.match(detail.innerHTML, /xe-profiles" open[\s\S]*xe-comparison" open/);
  ui.change('query', 'second sighting');
  assert.match(detail.innerHTML, /xe-encounters" open[\s\S]*Matching encounters[\s\S]*Second sighting &lt;script&gt;/);
  assert.doesNotMatch(detail.innerHTML, /<script>/);
});

test('Encounter record opens a merged dated History with duplicate sightings suppressed and paging intact', async () => {
  const entry = { ...observed, timeline: [...observed.timeline, ...Array.from({ length: 35 }, (_, i) =>
    ({ date: '2190-01-01', text: 'Earlier record ' + i }))] };
  const ui = fixture({ ...data, entries: [entry] });
  await ui.mount();
  const detail = ui.slot('detail');
  assert.match(detail.innerHTML, /Encounter record[\s\S]*2 encounters · 2 systems/);
  assert.match(detail.innerHTML, /2 Mar 2191[\s\S]*8 Nov 2193[\s\S]*A &amp; B, Perseus[\s\S]*Recurring activity at &lt;Rin&gt;/);
  assert.match(detail.innerHTML, /data-xe-value="history"[^>]*>[\s\S]*View encounter history/);
  ui.click('panel', 'history');
  assert.match(detail.innerHTML, /Second sighting &lt;script&gt;[\s\S]*Identification reconsidered[\s\S]*Arrival in Perseus/);
  assert.doesNotMatch(detail.innerHTML, /<script>/);
  assert.equal(detail.innerHTML.match(/Arrival in Perseus/g).length, 1);
  assert.equal(detail.innerHTML.match(/<li>/g).length, 30);
  ui.click('older');
  assert.equal(detail.innerHTML.match(/<li>/g).length, 38);
  assert.deepEqual(ui.calls, []);
});

test('Confirmed and conventional profiles never generate a spurious reclassification action', async () => {
  const chosen = { ...observed, assessment: { ...observed.assessment, status: 'Player confirmed' } };
  const other = { ...observed, id: 'c2', name: 'Other', assessment: { ...observed.assessment,
    candidate: 'conventional', label: 'Conventional civilisation' } };
  const ui = fixture({ ...data, entries: [chosen, other] });
  await ui.mount();
  const detail = ui.slot('detail');
  assert.match(detail.innerHTML, /Player confirmed · Star Swarm/);
  assert.doesNotMatch(detail.innerHTML, /Review as/);
  ui.click('select', other.id);
  assert.match(detail.innerHTML, /Highly probable · Conventional civilisation/);
  assert.doesNotMatch(detail.innerHTML, /Review as/);
  assert.match(detail.innerHTML, /Edit classification/);
});

test('Reclassification requires a current preview, cancellation is harmless and restore uses the same safeguards', async () => {
  const revised = { ...subject, classification: 'swarm', assigned: true, classificationLabel: 'Star Swarm',
    conflict: 'Check this record.', links: [], version: 'b' };
  const ui = fixture(data, input => {
    if (input.action === 'preview') return { token: 'preview', summary: ['Minor NPR → Star Swarm', 'Remove link · Boreal'] };
    if (input.action === 'assign') return { ...data, entries: [revised] };
    return data;
  });
  await ui.mount();
  ui.click('group', 'civilisations');
  ui.click('classify');
  ui.change('class', 'swarm');
  await ui.click('preview');
  assert.match(ui.slot('dialog').innerHTML, /Remove link · Boreal/);
  ui.click('close');
  await ui.click('confirm');
  assert.equal(ui.calls.length, 1);
  ui.click('classify');
  await ui.click('preview');
  await ui.click('confirm');
  assert.deepEqual(ui.calls.at(-1), ['updateXenology', {
    action: 'assign', entryId: subject.id, version: 'a', classification: 'swarm', customLabel: '', token: 'preview',
  }]);
  assert.match(ui.slot('detail').innerHTML, /Reclassified in GEA/);
  assert.match(ui.slot('detail').innerHTML, /Check this record/);
  ui.click('classify');
  await ui.click('restore');
  assert.equal(ui.calls.at(-1)[1].classification, '');
  await ui.click('confirm');
  assert.equal(ui.calls.at(-1)[1].action, 'restore');
  assert.doesNotMatch(ui.slot('detail').innerHTML, /Reclassified in GEA/);
  await ui.click('check');
  assert.deepEqual(ui.calls.at(-1), ['updateXenology', { action: 'check' }]);
});

test('Lore validates empty edits, preserves chapters on failure, confirms generation and targets the right topic', async () => {
  const ui = fixture(data, input => {
    if (input.text === 'error') throw new Error('<stale>');
    return data;
  });
  await ui.mount();
  ui.click('panel', 'lore');
  const box = ui.slot('dialog');
  ui.click('write', 'Language');
  await ui.click('confirm');
  assert.equal(ui.calls.length, 0);
  ui.change('text', 'error');
  await ui.click('confirm');
  assert.ok(box.open);
  assert.equal(ui.slot('error').textContent, '<stale>');
  ui.change('text', 'Two dialects');
  await ui.click('confirm');
  assert.deepEqual(ui.calls.at(-1)[1], { action: 'saveLore', entryId: 'race:1', version: 'a', topic: 'Language', text: 'Two dialects' });
  ui.click('openai', 'Architecture');
  assert.match(box.innerHTML, /uses API credits/);
  ui.click('close');
  assert.equal(ui.calls.length, 2);
  ui.click('local', 'Architecture');
  assert.match(box.innerHTML, /uses no API credits/);
  await ui.click('confirm');
  assert.deepEqual(ui.calls.at(-1), ['generateXenoLore', { entryId: 'race:1', version: 'a', topic: 'Architecture', provider: 'local' }]);
  ui.click('deleteLore', 'Language');
  await ui.click('confirm');
  assert.equal(ui.calls.at(-1)[1].confirmDeletion, true);
});

test('Manual creation supports custom entities in a blank archive and requests confirmation before deletion', async () => {
  const blank = { ...data, entries: [], syncRequired: true };
  const ui = fixture(blank, input => input.action === 'create' ? {
    ...data, entries: [{ ...subject, manual: true, classification: 'custom', name: 'Iris', classificationLabel: 'Plant' }], entryId: subject.id,
  } : blank);
  await ui.mount();
  assert.match(ui.root.innerHTML, /select Sync/);
  assert.match(ui.slot('detail').innerHTML, /Awaiting first contact/);
  ui.click('create');
  ui.change('name', 'Iris');
  ui.change('class', 'custom');
  assert.equal(ui.slot('custom-wrap').hidden, false);
  await ui.click('add');
  assert.equal(ui.calls.length, 0);
  ui.change('custom', 'Plant');
  await ui.click('add');
  assert.equal(ui.calls[0][1].customLabel, 'Plant');
  assert.match(ui.slot('detail').innerHTML, /Delete entry/);
  ui.click('remove');
  assert.equal(ui.calls.length, 1);
  await ui.click('confirm');
  assert.equal(ui.calls[1][1].action, 'remove');
  assert.match(ui.slot('detail').innerHTML, /Awaiting first contact/);
});

test('Concurrent changes submit once, and an old response cannot overwrite a switched campaign', async () => {
  let resolve;
  const ui = fixture(data, () => new Promise(done => { resolve = done; }));
  await ui.mount();
  const first = ui.click('check');
  ui.click('check');
  assert.equal(ui.calls.length, 1);
  await ui.mount({ campaignKey: 'second' });
  resolve({ ...data, civilisation: 'Previous empire' });
  await first;
  assert.equal(ui.root.inert, false);
  assert.doesNotMatch(ui.root.innerHTML, /Previous empire/);
});

test('A Search result opens the right report revision or the gallery and discards that target on return', async () => {
  const ui = fixture(data, () => ({
    reports: ['First', 'Second'].map(id => ({ id, title: id, files: [], gameDate: data.gameDate })), artwork: [],
  }));
  await ui.mount({ entryId: 'species:8', reportId: 'Second' });
  assert.equal(ui.calls[0][0], 'xenoReports');
  assert.equal(ui.calls[0][1].entryId, 'species:8');
  assert.match(ui.slot('reports').innerHTML, /<h4>Second<\/h4>/);
  await ui.mount({ entryId: 'race:1', reportId: 'gallery' });
  assert.match(ui.slot('reports').innerHTML, /Create artwork/);
  ui.click('panel', 'intelligence');
  ui.click('panel', 'reports');
  await new Promise(resolve => setImmediate(resolve));
  assert.match(ui.slot('reports').innerHTML, /<h4>First<\/h4>/);
});

const ship = {
  id: 'ship:"<secret>', name: 'Cutter <svg>', parentId: subject.id, kind: 'ship-class',
  classification: 'ship-class', classificationLabel: 'Ship class', links: [subject.id],
  sections: [{ title: 'Equipment', rows: [{ label: 'Sensors', value: 'Passive <img>' }] }],
  timeline: [{ date: '2192-03-01', text: 'Escorted a convoy' }],
};
const ground = {
  id: 'unit:7', name: 'Vanguard', parentId: subject.id, kind: 'ground-class',
  classification: 'ground-class', classificationLabel: 'Ground unit class',
  sections: [{ title: 'Damage', rows: [{ label: 'Penetrations', value: '6' }] }],
};
const archived = { ...ship, name: 'Picket', id: 'ship:9', stale: true, sections: [], timeline: [] };
const catalogue = {
  ...data, cards: [ship, ground, archived],
  entries: [species, { ...subject, sections: [...subject.sections,
    { title: 'Observed classes', rows: [{ label: ship.name, cardId: ship.id, value: '500 t' }] },
    { title: 'Ground observations', rows: [{ label: ground.name, cardId: ground.id, value: '10 hits' }] },
    { title: 'Archived classes', rows: [{ label: archived.name, cardId: archived.id, value: 'Last known record' }] },
  ] }],
};

test('Class cards open under the owning dossier and keep report, history and return navigation separate', async () => {
  const ui = fixture(catalogue, () => ({ reports: [], artwork: [] }));
  await ui.mount();
  const detail = ui.slot('detail');
  assert.equal(ui.slot('count').textContent, '1–2 of 2');
  assert.doesNotMatch(ui.slot('list').innerHTML, /Cutter|Vanguard|Picket/);
  assert.match(detail.innerHTML, /data-xe-act="card" data-xe-value="ship:&quot;&lt;secret&gt;"/);
  assert.equal(detail.innerHTML.match(/data-xe-act="card"/g).length, 3);
  ui.click('card', ship.id);
  assert.match(detail.innerHTML, /Cutter &lt;svg&gt;[\s\S]*Back to Arden &lt;script&gt;[\s\S]*Passive &lt;img&gt;/);
  assert.doesNotMatch(detail.innerHTML, /<svg>|<img>|<script>|Edit classification|Rename|[Rr]elationships|Lore|Vanguard/);
  ui.click('panel', 'links');
  assert.doesNotMatch(detail.innerHTML, /Link another dossier|Unlink/);
  assert.match(ui.slot('list').innerHTML, /data-xe-value="race:1"\s+aria-pressed="true"/);
  ui.click('panel', 'history');
  assert.match(detail.innerHTML, /Escorted a convoy/);
  assert.doesNotMatch(detail.innerHTML, /First contact/);
  ui.click('panel', 'reports');
  assert.equal(ui.calls.at(-1)[1].entryId, ship.id);
  ui.click('parent');
  ui.click('card', archived.id);
  assert.match(detail.innerHTML, /Picket[\s\S]*absent from the latest Sync/);
  ui.click('select', subject.id);
  assert.match(detail.innerHTML, /Edit classification/);
  ui.click('panel', 'links');
  assert.doesNotMatch(detail.innerHTML, /Cutter|Vanguard|Picket/);
});

test('Searching card evidence opens the matching section and returning restores its row, selection and filters', async () => {
  const ui = fixture(catalogue);
  await ui.mount();
  ui.click('group', 'civilisations');
  ui.change('filter', 'minor');
  ui.change('query', 'secret');
  assert.equal(ui.slot('count').textContent, 'No results');
  ui.change('query', 'penETRations');
  const detail = ui.slot('detail');
  assert.match(detail.innerHTML, /xe-facts" open>\s+<summary>Ground observations[\s\S]*xe-observation xe-match/);
  const section = { open: false };
  const source = { dataset: { xeAct: 'card', xeValue: ground.id }, closest: () => section, focus() { this.focused = true; } };
  detail.querySelectorAll = () => [{ ...source }, source];
  ui.click('card', ground.id, source);
  assert.match(detail.innerHTML, /Ground unit class[\s\S]*Vanguard[\s\S]*Penetrations[\s\S]*6/);
  assert.doesNotMatch(detail.innerHTML, /Passive/);
  ui.click('parent');
  assert.ok(section.open && source.focused);
  assert.match(detail.innerHTML, /Arden &lt;script&gt;[\s\S]*xe-observation xe-match/);
  await ui.mount({ revision: 2 });
  assert.match(ui.root.innerHTML, /Search civilisations[\s\S]*value="penETRations"[\s\S]*value="minor" selected/);
  ui.change('query', 'convoy');
  assert.match(detail.innerHTML, /Observed classes[\s\S]*xe-observation xe-match/);
});

test('Search and notifications can target class cards, report revisions and galleries without crossing dossiers', async () => {
  const ui = fixture(catalogue, () => ({
    reports: ['Latest', 'Original'].map(id => ({ id, title: id, files: [], gameDate: data.gameDate })), artwork: [],
  }));
  await ui.mount({ entryId: ship.id });
  assert.match(ui.slot('detail').innerHTML, /Passive &lt;img&gt;/);
  await ui.mount({ entryId: ground.id, reportId: 'Original' });
  assert.equal(ui.calls.at(-1)[1].entryId, ground.id);
  assert.match(ui.slot('reports').innerHTML, /<h4>Original<\/h4>/);
  await ui.mount({ entryId: archived.id, reportId: 'gallery' });
  assert.equal(ui.calls.at(-1)[1].entryId, archived.id);
  assert.match(ui.slot('reports').innerHTML, /Create artwork/);
  ui.click('parent');
  ui.click('panel', 'reports');
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(ui.calls.at(-1)[1].entryId, subject.id);
  assert.match(ui.slot('reports').innerHTML, /<h4>Latest<\/h4>/);
});

test('Older observations and orphaned cards remain inert, with missing report targets cleared', async () => {
  const orphan = fixture({ ...catalogue, cards: [{ ...ship, parentId: 'absent' }, { ...ground, parentId: species.id }] });
  await orphan.mount({ entryId: ship.id, reportId: 'gallery' });
  assert.match(orphan.slot('message').textContent, /no longer in the register/);
  assert.deepEqual(orphan.calls, []);
  assert.doesNotMatch(orphan.slot('detail').innerHTML, /data-xe-act="card"/);
  const legacy = fixture({ ...catalogue, cards: undefined });
  await legacy.mount();
  assert.match(legacy.slot('detail').innerHTML, /Cutter &lt;svg&gt;[\s\S]*500 t/);
  assert.doesNotMatch(legacy.slot('detail').innerHTML, /data-xe-act="card"/);
});
