// Run with node --test tools/test_science_ui.mjs (Node 22.7 or later).
import test from 'node:test';
import assert from 'node:assert/strict';
import { app, navigationLayout } from '../ui/src/views.js';
import { createScienceView } from '../ui/src/science.js';

const pages = ['terraforming', 'archaeology', 'xenotechnology'];
const defaultGroup = { id: 'science', name: 'Science', collapsed: false, pages };
const group = layout => layout.find(entry => entry.id === 'science');

test('Science migration preserves custom folders, selection and an explicit later move', () => {
  assert.deepEqual(group(navigationLayout()), defaultGroup);
  const custom = { id: 'section-3', name: 'Engineering', collapsed: true, pages: ['terraforming'] };
  const layout = navigationLayout({ navigationLayout: [custom, 'map'] });
  assert.deepEqual(layout[0], custom);
  assert.deepEqual(group(layout).pages, pages.slice(1));
  assert.deepEqual(navigationLayout({ navigationLayout: layout }), layout);
  const saved = { navigationLayout: [{ ...defaultGroup, collapsed: true, pages: pages.slice(1) }, 'terraforming'] };
  assert.ok(navigationLayout(saved).includes('terraforming'));
  const html = app({ settings: saved }, { page: 'archaeology' });
  assert.match(html, /id="nav-science" hidden/);
  assert.match(html, /data-page="archaeology"[^>]*aria-current="page"/);
  assert.match(html, /id="archaeology-view"/);
});

const day = '2309-12-19';
const planet = { bodyId: 21, systemId: 1, systemName: 'Sol', bodyName: 'Titan', gameDate: day };
const site = {
  ...planet, kind: 'ruin', stage: 'recovering', present: true, civilisation: 'Arden', civilisationKey: 'alpha',
  timeline: [{ date: day, text: 'Two sites remain.' }], remainingRecoverySites: 2,
  lore: { motif: '<script>test</script>' }, fragments: [{ title: 'The almanac', date: day, text: 'Under two suns' }],
};
const data = {
  civilisation: 'Union', gameDate: day, ruins: [
    site, { ...site, bodyName: 'Vesta', bodyId: 22, fragments: [] },
    { ...site, bodyName: 'Xeta', bodyId: 23, civilisationKey: 'beta', fragments: [] },
  ],
  constructs: [
    { ...planet, kind: 'construct', stage: 'dormant', constructId: 5, researchField: 'Hidden field', researchBonusPercent: 18,
      lore: { response: 'Hidden response' } },
    { ...planet, kind: 'construct', stage: 'active', constructId: 6, researchField: 'Energy', researchBonusPercent: 40,
      lore: { response: 'The rings aligned.' } },
  ],
  biospheres: [{ ...planet, reportId: 'survey01', chemistry: 'Methane', complexity: 'Microbial',
    organisms: [{ name: 'gold blades', role: 'Producer', appearance: 'fins', size: '5 mm', behaviour: 'It bends.' }] }],
};

function fixture(result = data) {
  const actions = [];
  const view = createScienceView({
    request: async (op, input) => {
      assert.equal(op, 'science');
      assert.deepEqual(input, {});
      return result;
    },
    onOpenSection: page => actions.push(page),
    onOpenDossier: (...args) => actions.push(args),
    onOpenSystem: (...args) => actions.push(args),
  });
  const handlers = {};
  const controls = new Map();
  const root = {
    addEventListener(name, handler) { handlers[name] = handler; },
    querySelector(selector) {
      if (!controls.has(selector)) controls.set(selector, { focus() {}, querySelector: () => ({ focus() {} }) });
      return controls.get(selector);
    },
  };
  const control = name => root.querySelector('[data-sci-' + name + ']');
  return {
    root, actions, control,
    async mount(group, campaignKey = 'campaign') {
      view.mount(root, { group, campaignKey });
      await Promise.resolve();
      assert.doesNotMatch(root.innerHTML, /role="alert"/);
    },
    click(dataset) { handlers.click({ target: { closest: () => ({ dataset }) } }); },
    filter(name, value) { handlers.input({ target: { value, matches: sel => sel === '[data-sci-' + name + ']' } }); },
  };
}

test('Briefing opens survey, system and register links. A previous campaign cannot retain a search.', async () => {
  const ui = fixture();
  await ui.mount('science');
  assert.match(ui.root.innerHTML, /2 identified civilisations/);
  assert.match(ui.control('detail').innerHTML, /gold blades/);
  ui.click({ sciDossier: '' });
  ui.click({ sciSystem: '' });
  ui.click({ sciPage: 'archaeology', sciIndex: '1' });
  assert.deepEqual(ui.actions, [[1, 21, 'survey01'], [1, 21], 'archaeology']);
  await ui.mount('archaeology');
  assert.match(ui.control('detail').innerHTML, /Vesta/);
  ui.filter('search', 'almanac');
  assert.match(ui.control('count').textContent, /1 of 1/);
  const record = ui.control('detail').innerHTML;
  assert.match(record, /Two sites remain/);
  assert.match(record, /Under two suns/);
  assert.match(record, /&lt;script&gt;/);
  assert.match(record, /Vesta/);
  assert.doesNotMatch(record, /Xeta|<script>/);
  ui.click({ sciRelated: '1' });
  assert.match(ui.control('detail').innerHTML, /Vesta/);
  ui.filter('search', 'missing');
  assert.ok(ui.control('detail').hidden);
  await ui.mount('archaeology', 'new campaign');
  assert.equal(ui.control('detail').hidden, false);
  assert.match(ui.control('count').textContent, /3 of 3/);
});

test('Dormant constructs show no research and active constructs link to the right world', async () => {
  const ui = fixture();
  await ui.mount('xenotechnology');
  assert.doesNotMatch(ui.control('detail').innerHTML, /Hidden field|18%|Hidden response/);
  ui.filter('search', 'Hidden field');
  assert.ok(ui.control('detail').hidden);
  ui.click({ sciReset: '' });
  ui.filter('filter', 'Active');
  assert.match(ui.control('detail').innerHTML, /Energy/);
  assert.match(ui.control('detail').innerHTML, /40%/);
  assert.match(ui.control('detail').innerHTML, /The rings aligned/);
  ui.click({ sciDossier: '' });
  assert.deepEqual(ui.actions, [[1, 21, null]]);
});

test('No records and older archives have a clear route forward', async () => {
  const ui = fixture({ syncRequired: true });
  await ui.mount('science');
  assert.match(ui.root.innerHTML, /select Sync/);
  assert.match(ui.root.innerHTML, /Generate an initial survey/);
  await ui.mount('archaeology');
  assert.match(ui.root.innerHTML, /geological surveys/);
  await ui.mount('xenotechnology');
  assert.match(ui.root.innerHTML, /No ancient constructs/);
});

test('Search covers later pages, including organisms, and opening the selected world survives a return', async () => {
  const biospheres = Array.from({ length: 12 }, (_, i) => ({
    ...data.biospheres[0], bodyName: `Idris ${i + 1}`, bodyId: i + 1, reportId: `report${i + 1}`,
    organisms: [{ ...data.biospheres[0].organisms[0], name: i === 11 ? 'Teal grazer' : 'Copper grazer' }],
  }));
  const ui = fixture({ biospheres });
  await ui.mount('science');
  ui.click({ sciStep: '1' });
  assert.match(ui.control('count').textContent, /9–12 of 12/);
  ui.filter('search', 'TEAL');
  assert.match(ui.control('count').textContent, /1 of 1/);
  ui.click({ sciDossier: '' });
  assert.deepEqual(ui.actions, [[1, 12, 'report12']]);
  await ui.mount('archaeology');
  await ui.mount('science');
  assert.match(ui.control('detail').innerHTML, /Idris 12/);
});

test('A late response cannot replace a newer briefing', async () => {
  const queued = [];
  const view = createScienceView({ request: () => new Promise(resolve => queued.push(resolve)) });
  const root = { addEventListener() {} };
  view.mount(root, { group: 'science', revision: 1 });
  view.mount(root, { group: 'science', revision: 2 });
  queued[1]({ civilisation: 'Current campaign' });
  await Promise.resolve();
  queued[0]({ civilisation: 'Old campaign' });
  await Promise.resolve();
  assert.match(root.innerHTML, /Current campaign/);
  assert.doesNotMatch(root.innerHTML, /Old campaign/);
});
