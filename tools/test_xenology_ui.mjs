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
    click(xeAct, xeValue) {
      return handlers.click({ target: { closest: () => ({ dataset: { xeAct, xeValue } }) } });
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
