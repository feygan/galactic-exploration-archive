// Run with node --test tools/test_dossier_delete.mjs (Node 22.7 or later).
import test from 'node:test';
import assert from 'node:assert/strict';
import { createDossierView } from '../ui/src/dossier.js';

const body = { bodyId: 41, bodyName: 'Kepler <b>', canGenerate: true, reports: [], artwork: [] };
const initial = { id: 'base', title: 'Survey <01>', kind: 'initial', baselineSource: true, files: [] };
const later = { id: 'recent', title: 'Survey 02', kind: 'resurvey', files: [] };
const current = {
  ...body, reports: [later, initial], baselineAvailable: true, baselineReportId: initial.id, latestReportId: later.id,
};
const nextTick = () => new Promise(resolve => setImmediate(resolve));

// Exercise the view's actual listeners. Preview, editor and Electron APIs aren't needed for deletion.
async function fixture(start, response = body) {
  const calls = [];
  const handlers = {};
  const form = {
    elements: { namedItem: () => null },
    addEventListener(name, listener) { this[name] = listener; },
    querySelector() { return { addEventListener() {} }; },
  };
  const dialog = {
    open: false, getAttribute: () => 'dossier-dialog-title',
    showModal() { this.open = true; }, close() { this.open = false; },
    querySelector() { return form; },
  };
  const root = {
    setAttribute() {}, removeAttribute() {}, removeEventListener() {},
    addEventListener(name, listener) { handlers[name] = listener; },
    querySelector(selector) {
      if (selector === '[data-dossier-dialog]') return dialog;
      if (selector.endsWith('-form]')) return form;
      return null;
    },
  };
  const view = createDossierView({
    async request(op, payload) {
      if (op === 'dossier') return start;
      calls.push([op, payload]);
      return response;
    },
  });
  view.mount(root, { bodyId: body.bodyId });
  await nextTick();
  return {
    root, dialog, calls, view,
    press(dossierAction, dossierEntry) {
      const button = { dataset: { dossierAction, dossierEntry } };
      handlers.click({ target: { closest: selector => selector === '[data-dossier-action]' ? button : null } });
    },
    artwork() {
      const tab = { dataset: { dossierTab: 'artwork' }, hasAttribute: name => name === 'data-dossier-tab' };
      handlers.click({ target: { closest: () => tab } });
    },
    async submit() {
      form.submit({ preventDefault() {}, stopPropagation() {} });
      await nextTick();
    },
  };
}

test('Each report kind has a named delete action even without a file or preview', async () => {
  for (const kind of ['initial', 'resurvey', 'manual', 'imported']) {
    const ui = await fixture({ ...body, reports: [{ id: kind, kind, title: 'Test' }] });
    assert.match(ui.root.innerHTML, /data-dossier-action="delete-report"[^>]*>.*?Delete report/);
    assert.ok(ui.root.innerHTML.includes('data-dossier-entry="' + kind + '" aria-label="Delete report'));
    ui.press('delete-report');
    assert.match(ui.dialog.innerHTML, /Delete this report/);
    assert.match(ui.dialog.innerHTML, /autofocus/);
    assert.deepEqual(ui.calls, []);
    await ui.submit();
    assert.deepEqual(ui.calls, [['deleteDossier', { bodyId: 41, reportId: kind, confirmDeletion: true }]]);
    assert.match(ui.root.innerHTML, /No survey report linked/);
  }
});

test('Deleting a non-selected source warns about the assessment and keeps later editions', async () => {
  const ui = await fixture(current, { ...body, reports: [{ ...later, baselineRetired: true }] });
  assert.match(ui.root.innerHTML, /Survey outcome source/);
  assert.doesNotMatch(ui.root.innerHTML, /Survey <01>/);
  ui.press('delete-report', initial.id);
  assert.match(ui.dialog.innerHTML, /Survey &lt;01&gt;/);
  assert.match(ui.dialog.innerHTML, /Delete report and outcome/);
  assert.match(ui.dialog.innerHTML, /Other reports and gallery artwork stay saved/);
  await ui.submit();
  assert.deepEqual(ui.calls, [['deleteDossier', { bodyId: 41, reportId: initial.id, confirmDeletion: true }]]);
  assert.match(ui.root.innerHTML, /data-dossier-report="recent" aria-pressed="true"/);
  assert.match(ui.root.innerHTML, /Previous survey outcome/);
  assert.match(ui.root.innerHTML, /Generate initial survey/);
});

test('A verified import can be the outcome source and retired editions do not clear a newer assessment', async () => {
  const imported = { ...initial, id: 'import', kind: 'imported', title: 'Verified import' };
  const retired = { ...initial, baselineSource: false, baselineRetired: true };
  const manifest = { ...current, reports: [imported, retired], baselineReportId: imported.id, latestReportId: imported.id };
  const ui = await fixture(manifest, { ...manifest, reports: [imported] });
  ui.press('delete-report', retired.id);
  assert.doesNotMatch(ui.dialog.innerHTML, /Delete report and outcome/);
  await ui.submit();
  assert.deepEqual(ui.calls, [['deleteDossier', { bodyId: 41, reportId: retired.id, confirmDeletion: true }]]);
  ui.press('generate-report');
  assert.match(ui.dialog.innerHTML, /value="resurvey" selected/);
  ui.press('cancel-dialog');
  ui.press('delete-report');
  assert.match(ui.dialog.innerHTML, /Verified import/);
  assert.match(ui.dialog.innerHTML, /Delete report and outcome/);
});

test('Clearing only the outcome preserves both reports and offers a fresh initial survey', async () => {
  const retired = current.reports.map(report => ({ ...report, baselineSource: false, baselineRetired: true }));
  const ui = await fixture(current, { ...body, reports: retired });
  assert.match(ui.root.innerHTML, /data-dossier-action="delete-outcome"/);
  ui.press('delete-outcome');
  assert.match(ui.dialog.innerHTML, /Kepler &lt;b&gt;/);
  assert.match(ui.dialog.innerHTML, /All reports and artwork stay/);
  await ui.submit();
  assert.deepEqual(ui.calls, [['deleteSurveyOutcome', { bodyId: 41, reportId: 'base', confirmDeletion: true }]]);
  assert.doesNotMatch(ui.root.innerHTML, /data-dossier-action="delete-outcome"/);
  assert.match(ui.root.innerHTML, /data-dossier-report="base"/);
  assert.match(ui.root.innerHTML, /data-dossier-report="recent"/);
  ui.press('generate-report');
  assert.match(ui.dialog.innerHTML, /value="initial" selected/);
  assert.doesNotMatch(ui.dialog.innerHTML, /value="resurvey"/);
});

test('Cancellation and navigation away invalidate confirmations', async () => {
  const ui = await fixture(current);
  ui.press('delete-report');
  assert.doesNotMatch(ui.dialog.innerHTML, /Delete report and outcome/);
  ui.press('cancel-dialog');
  await ui.submit();
  ui.press('delete-outcome');
  ui.view.unmount();
  await ui.submit();
  assert.deepEqual(ui.calls, []);
});

test('A gallery trash button targets the specified image even while another image is selected', async () => {
  const keep = { id: 'keep', name: 'Globe.png', createdAt: '2026-02-09' };
  const remove = { id: 'old', name: 'Model.jpg', sourceKind: 'terraforming', createdAt: '2026-01-01' };
  const ui = await fixture({ ...current, artwork: [keep, remove] }, { ...current, artwork: [keep] });
  ui.artwork();
  assert.match(ui.root.innerHTML, /data-dossier-entry="old" aria-label="Delete artwork/);
  ui.press('delete-artwork', remove.id);
  assert.match(ui.dialog.innerHTML, /Model.jpg/);
  assert.deepEqual(ui.calls, []);
  await ui.submit();
  assert.deepEqual(ui.calls, [['deleteArtwork', { bodyId: 41, fileId: remove.id, confirm: true }]]);
  assert.match(ui.root.innerHTML, /data-dossier-artwork="keep" aria-pressed="true"/);
  assert.doesNotMatch(ui.root.innerHTML, /Model.jpg/);
});
