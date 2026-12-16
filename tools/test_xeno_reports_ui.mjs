// Exercise the Xenology report panel with an offline desktop bridge.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mountXenoReports } from '../ui/src/xeno-reports.js';

const tick = () => new Promise(resolve => setImmediate(resolve));
const manifest = {
  reports: [
    { id: 'second', gameDate: '2244-10-10', title: 'Field journal', files: [{ id: 'pdf2', kind: 'pdf' }] },
    { id: 'first', gameDate: '2210-01-01', title: '<script>Rill</script>', review: true, canIllustrate: true,
      files: [{ id: 'pdf1', kind: 'pdf' }, { id: 'json1', kind: 'json' }] },
  ],
  artwork: [{ id: 'picture', name: 'Red tide', settings: { method: 'imported', gameDate: '2210-01-01' } }],
  version: '123', reportTypes: ['Intelligence assessment'], artTypes: ['Species portrait'],
  reportClassification: 'Internal', providers: { openai: { available: false } },
};

async function fixture(reportId) {
  const handlers = {}, captured = [], data = structuredClone(manifest);
  const info = { setAttribute() {} };
  const dialog = {
    addEventListener() {}, showModal() { this.open = true; }, close() { this.open = false; },
    querySelector() { return null; }, querySelectorAll() { return []; },
  };
  const root = {
    setAttribute() {}, removeAttribute() {},
    addEventListener(type, handler) { handlers[type] = handler; },
    querySelector(selector) {
      return ({ dialog, '[data-xr-feedback]': info })[selector];
    },
    querySelectorAll() { return []; },
  };
  const destroy = mountXenoReports(root, {
    entry: { id: 'race:23' }, reportId,
    request: async (op, payload) => {
      captured.push([op, payload]);
      if (op === 'deleteXenoReport') data.reports = data.reports.filter(r => r.id !== payload.reportId);
      return data;
    },
    saveFile: async payload => captured.push(['saveFile', payload]),
  });
  await tick();
  return {
    root, captured, dialog, destroy,
    async click(xrAction, xrId) {
      handlers.click({ target: { closest: () => ({ dataset: { xrAction, xrId } }) }, stopPropagation() {} });
      await tick();
    },
  };
}

test('Xenology finds older revisions, escapes titles and scopes exports and filings', async () => {
  const { root, captured, click, destroy } = await fixture('first');
  assert.match(root.innerHTML, /Review · earlier evidence/);
  assert.match(root.innerHTML, /&lt;script&gt;/);
  assert.doesNotMatch(root.innerHTML, /<script>/);
  assert.match(root.innerHTML, /Illustrate report/);
  await click('export', 'json1');
  assert.deepEqual(captured.at(-1), ['saveFile', { xenoId: 'race:23', fileId: 'json1' }]);
  await click('file');
  assert.deepEqual(captured.at(-1), ['keepHistoricalRecord',
    { entryId: 'race:23', reportKind: 'xeno', reportId: 'first', version: '123' }]);
  await click('delete');
  assert.equal(captured.length, 3);
  await click('confirmed');
  assert.equal(captured.at(-1)[0], 'deleteXenoReport');
  assert.equal(captured.at(-1)[1].reportId, 'first');
  assert.equal(captured.at(-1)[1].confirmDeletion, true);
  assert.doesNotMatch(root.innerHTML, /Review · earlier evidence/);
  destroy();
});

test('A direct gallery link opens artwork and permits prompts without a hosted provider', async () => {
  const { root, captured, dialog, click, destroy } = await fixture('gallery');
  assert.match(root.innerHTML, /View image/);
  assert.match(root.innerHTML, /Red tide/);
  await click('create');
  assert.match(dialog.innerHTML, /Species portrait/);
  assert.match(dialog.innerHTML, /Reference image/);
  assert.match(dialog.innerHTML, /Prepare prompt/);
  assert.doesNotMatch(dialog.innerHTML, /Generate with OpenAI/);
  await click('close');
  await click('reports');
  await click('create');
  assert.match(dialog.innerHTML, /Intelligence assessment/);
  assert.match(dialog.innerHTML, /Generate offline/);
  assert.equal(captured.length, 1);
  destroy();
});
