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

function fixture(result = data, save) {
  const actions = [];
  const view = createScienceView({
    request: async (op, input) => {
      if (op === 'updateScience' || op === 'deleteSurveyOutcome') {
        actions.push(input);
        return save(input, op);
      }
      assert.equal(op, 'science');
      assert.deepEqual(input, {});
      return typeof result === 'function' ? result() : result;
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
      if (!controls.has(selector)) controls.set(selector, {
        focus() { this.focused = true; },
        showModal() { this.open = true; },
        close() { this.open = false; },
        querySelector: () => ({ focus() {} }),
      });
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
    click(dataset) { return handlers.click({ target: { closest: () => ({ dataset }) } }); },
    filter(name, value) {
      control(name).value = value;
      handlers.input({ target: { value, matches: sel => sel === '[data-sci-' + name + ']' } });
    },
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

const original = {
  ...site, siteKey: 'sol-titan', auroraCivilisation: 'Arden', auroraCivilisationKey: 'alpha',
  auroraCivilisationTechLevel: 1, appearance: 'A slate wall.', stage: 'completed', present: false,
  remainingRecoverySites: 0, fragments: [{ ...site.fragments[0], fragmentId: 'one' }],
};
const second = { ...site, bodyId: 30, bodyName: 'Vesta', siteKey: 'sol-vesta',
  civilisation: 'Venn', civilisationKey: 'beta', auroraCivilisation: 'Venn', auroraCivilisationKey: 'beta' };
const catalogue = {
  civilisations: [
    { civilisation: 'Arden', civilisationKey: 'alpha', siteCount: 1 },
    { civilisation: 'Venn', civilisationKey: 'beta', siteCount: 1 },
    { civilisation: 'Venn', civilisationKey: 'gamma', siteCount: 0 },
  ],
  ruins: [original, second],
};
const assigned = { ...original, assigned: true, civilisation: 'Venn', civilisationKey: 'beta',
  civilisationTechLevel: 4, lore: { history: 'People of the salt sea.' } };

test('Completed ruins can join another civilisation and revert with the Aurora evidence intact', async () => {
  const ui = fixture(catalogue, input => input.civilisationKey ? { ...catalogue, ruins: [assigned, second] } : catalogue);
  await ui.mount('archaeology');
  const record = ui.control('detail');
  assert.match(record.innerHTML, /Recovery complete/);
  assert.match(record.innerHTML, /Venn · 1 site · Vesta · Sol/);
  assert.match(record.innerHTML, /Venn · 0 sites · gamma/);
  assert.doesNotMatch(record.innerHTML, /Other sites of/);
  ui.filter('civilisation', 'beta');
  assert.equal(ui.control('assign').disabled, false);
  await ui.click({ sciAssign: '' });
  assert.deepEqual(ui.actions, [{ siteKey: 'sol-titan', action: 'assign', civilisationKey: 'beta' }]);
  assert.match(record.innerHTML, /Arden · TL 1/);
  assert.match(record.innerHTML, /People of the salt sea/);
  assert.match(record.innerHTML, /Other sites of Venn/);
  assert.match(record.innerHTML, /data-sci-restore/);
  assert.equal(ui.control('civilisation').focused, true);
  ui.click({ sciRelated: '1' });
  assert.match(record.innerHTML, /<h2[^>]*>Vesta/);
  ui.filter('search', 'salt sea');
  assert.equal(ui.control('count').textContent, '1–1 of 1');
  await ui.click({ sciRestore: '' });
  assert.deepEqual(ui.actions.at(-1), { siteKey: 'sol-titan', action: 'assign', civilisationKey: '' });
  assert.doesNotMatch(record.innerHTML, /data-sci-restore|Other sites of|salt sea/);
  assert.match(record.innerHTML, /Arden · Shared history/);
  assert.equal(ui.control('count').textContent, '1–2 of 2');
});

test('Assigning an unidentified ruin clears a conflicting stage filter and keeps the edited site selected', async () => {
  const unknown = { ...original, civilisation: null, auroraCivilisation: null, auroraCivilisationKey: null,
    civilisationKey: null, stage: 'discovered', lore: {}, present: true };
  const ui = fixture({ ...catalogue, ruins: [unknown, second] }, () => ({
    ...catalogue, ruins: [{ ...assigned, stage: 'identified', auroraCivilisation: null }, second],
  }));
  await ui.mount('archaeology');
  ui.filter('filter', 'Discovered');
  ui.filter('civilisation', 'beta');
  await ui.click({ sciAssign: '' });
  assert.equal(ui.control('detail').hidden, false);
  assert.match(ui.control('detail').innerHTML, /Identified/);
  assert.match(ui.control('detail').innerHTML, /Unidentified/);
  assert.match(ui.control('detail').innerHTML, /Other sites of Venn/);
});

test('Scoped edits require confirmation and correctly target the selected fragment, site or shared history', async () => {
  const ui = fixture(catalogue, ({ action }) => {
    if (action === 'deleteSiteLore') return { ...catalogue, ruins: [{ ...original, appearance: null, siteLoreDeleted: true }] };
    if (action === 'deleteFragment') return { ...catalogue, ruins: [{ ...original, fragments: [] }] };
    return catalogue;
  });
  await ui.mount('archaeology');
  const dialog = ui.control('dialog');
  const record = ui.control('detail');
  ui.click({ sciEdit: 'deleteCivilisationLore' });
  assert.match(dialog.innerHTML, /Arden across all its sites/);
  ui.click({ sciCancel: '' });
  assert.equal(dialog.open, false);
  assert.equal(ui.actions.length, 0);
  const confirm = async action => {
    assert.ok(record.innerHTML.includes(`data-sci-edit="${action}"`));
    ui.click({ sciEdit: action, sciFragment: '0' });
    assert.equal(dialog.open, true);
    await ui.click({ sciConfirm: '' });
    assert.equal(dialog.open, false);
  };
  const shared = { siteKey: 'sol-titan', confirmDeletion: true };
  await confirm('regenerateCivilisationLore');
  assert.deepEqual(ui.actions.at(-1), { ...shared, action: 'regenerateCivilisationLore', civilisationKey: 'alpha' });
  await confirm('deleteSiteLore');
  assert.deepEqual(ui.actions.at(-1), { ...shared, action: 'deleteSiteLore' });
  assert.doesNotMatch(record.innerHTML, /slate wall|deleteSiteLore/);
  assert.match(record.innerHTML, /The almanac/);
  await confirm('regenerateSiteLore');
  assert.match(record.innerHTML, /slate wall/);
  await confirm('regenerateFragment');
  assert.deepEqual(ui.actions.at(-1), { ...shared, action: 'regenerateFragment', fragmentId: 'one' });
  await confirm('deleteFragment');
  assert.deepEqual(ui.actions.at(-1), { ...shared, action: 'deleteFragment', fragmentId: 'one' });
  assert.doesNotMatch(record.innerHTML, /The almanac/);
});

test('Construct edits protect dormant details and handle errors without dropping the selected record', async () => {
  const ui = fixture({ constructs: [{ ...data.constructs[0], siteKey: 'tower', lore: { form: 'A tower.', response: 'Hidden' } }] },
    () => { throw new Error('<unavailable>'); });
  await ui.mount('xenotechnology');
  const record = ui.control('detail');
  assert.match(record.innerHTML, /regenerateSiteLore/);
  assert.doesNotMatch(record.innerHTML, /Hidden|CivilisationLore|data-sci-assign/);
  ui.click({ sciEdit: 'deleteSiteLore' });
  assert.match(ui.control('dialog').innerHTML, /construct notes/);
  await ui.click({ sciConfirm: '' });
  assert.match(ui.control('dialog').innerHTML, /&lt;unavailable&gt;/);
  assert.deepEqual(ui.actions[0], { siteKey: 'tower', action: 'deleteSiteLore', confirmDeletion: true });
  assert.match(record.innerHTML, /A tower/);
  assert.equal(ui.root.querySelector('.sci-register').inert, false);
});

test('Legacy register is read-only until the first Sync', async () => {
  const ui = fixture({ ...catalogue, syncRequired: true });
  await ui.mount('archaeology');
  assert.doesNotMatch(ui.control('detail').innerHTML, /data-sci-assign|data-sci-edit/);
});

test('An unfinished assignment cannot replace a different campaign or submit twice', async () => {
  let finish;
  const ui = fixture(catalogue, () => new Promise(resolve => { finish = resolve; }));
  await ui.mount('archaeology');
  ui.filter('civilisation', 'beta');
  const save = ui.click({ sciAssign: '' });
  ui.click({ sciAssign: '' });
  assert.equal(ui.actions.length, 1);
  await ui.mount('archaeology', 'other campaign');
  finish({ ...catalogue, ruins: [assigned] });
  await save;
  assert.doesNotMatch(ui.control('detail').innerHTML, /salt sea/);
});

test('Field guide deletes only the chosen outcome, refreshes and offers the correct planetary dossier', async () => {
  const biosphere = { ...data.biospheres[0], baselineReportId: 'initial01', reportId: 'resurvey03' };
  let reads = 0;
  const ui = fixture(() => ({ biospheres: ++reads === 1 ? [biosphere] : [] }), (input, op) => {
    assert.equal(op, 'deleteSurveyOutcome');
    return { reports: ['initial01', 'resurvey03'] };
  });
  await ui.mount('science');
  assert.match(ui.control('detail').innerHTML, /Delete survey outcome/);
  ui.click({ sciEdit: 'deleteSurveyOutcome' });
  assert.match(ui.control('dialog').innerHTML, /Titan in Sol/);
  assert.match(ui.control('dialog').innerHTML, /saved reports and artwork stay unchanged/);
  ui.click({ sciCancel: '' });
  assert.equal(ui.actions.length, 0);
  ui.click({ sciEdit: 'deleteSurveyOutcome' });
  await ui.click({ sciConfirm: '' });
  assert.deepEqual(ui.actions, [{ bodyId: 21, reportId: 'initial01', confirmDeletion: true }]);
  assert.equal(reads, 2);
  assert.match(ui.root.innerHTML, /Survey outcome deleted for Titan/);
  assert.match(ui.root.innerHTML, /Generate an initial survey/);
  ui.click({ sciCleared: '' });
  assert.deepEqual(ui.actions[1], [1, 21, null]);
});

test('A pending field guide delete cannot refresh another campaign', async () => {
  let finish;
  const ui = fixture({ biospheres: [{ ...data.biospheres[0], baselineReportId: 'initial01' }] },
    () => new Promise(resolve => { finish = resolve; }));
  await ui.mount('science');
  ui.click({ sciEdit: 'deleteSurveyOutcome' });
  const deletion = ui.click({ sciConfirm: '' });
  await ui.mount('archaeology', 'other campaign');
  finish({});
  await deletion;
  assert.match(ui.root.innerHTML, /Archaeological sites/);
  assert.doesNotMatch(ui.root.innerHTML, /outcome deleted/);
});
