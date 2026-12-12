// Run with node --test tools/test_record_delete.mjs.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as reports from '../ui/src/event-report.js';
import { createArtworkView } from '../ui/src/artwork.js';
import { createGovernmentRecords } from '../ui/src/government-records.js';

const tick = () => new Promise(resolve => setImmediate(resolve));
const submit = { preventDefault() {}, stopPropagation() {} };

function fixture() {
  const nodes = new Map();
  function querySelector(selector) {
    if (selector.includes('preview]') || selector.includes('viewport]')) return null;
    if (!nodes.has(selector)) nodes.set(selector, {
      querySelector, querySelectorAll: () => [], events: {}, classList: { toggle() {} },
      addEventListener(name, fn) { this.events[name] = fn; }, getAttribute: () => 'heading',
      elements: { namedItem: () => null }, setAttribute() {}, removeAttribute() {}, focus() {},
      showModal() { this.open = true; }, close() { this.open = false; },
    });
    return nodes.get(selector);
  }
  const root = querySelector('root');
  const click = (selector, dataset) => root.events.click({ target: {
    closest: name => name === selector ? { dataset } : null,
  } });
  return { root, find: querySelector, click };
}

test('Every record viewer can delete a non-selected imported report without files or an active subject', async () => {
  for (const [kind, identity] of [
    ['Event', { eventId: 'e' }], ['Stellar', { systemId: 2, starId: null }], ['Stellar', { systemId: 2, starId: 3 }],
    ['Fleet', { fleetId: 'f' }], ['Ship', { shipId: 4 }], ['Colony', { colonyId: 7 }], ['Commander', { commanderId: 8 }],
    ['Sector', { sectorId: 2 }], ['Academy', { academyId: '23' }], ['ShipClass', { classId: 4 }],
  ]) {
    const { root, find, click } = fixture();
    const calls = [];
    const data = { event: {}, target: {}, canGenerate: false, reports: [
      { id: 'current', title: 'Current' }, { id: 'old', title: '<Old>', provider: 'imported', canEdit: false },
    ] };
    const view = reports['create' + kind + 'ReportView']({
      async request(op, args) {
        calls.push([op, args]);
        return calls.length === 1 ? data : { ...data, reports: data.reports.slice(0, 1) };
      },
    });
    view.mount(root, identity);
    await tick();
    assert.equal(root.innerHTML.match(/data-event-report-delete-id=/g).length, 2);
    const remove = () => click('[data-event-report-delete-id]', { eventReportDeleteId: 'old' });
    remove();
    const dialog = find('[data-event-report-dialog]');
    assert.match(dialog.innerHTML, /&lt;Old&gt;/);
    assert.equal(calls.length, 1);
    click('[data-event-report-action]', { eventReportAction: 'cancel' });
    find('form').events.submit(submit);
    assert.equal(calls.length, 1);
    remove();
    find('form').events.submit(submit);
    await tick();
    assert.deepEqual(calls[1], ['delete' + kind + 'Report', { ...identity, reportId: 'old', confirmDeletion: true }]);
    assert.match(root.innerHTML, /data-event-report-id="current" aria-pressed="true"/);
    assert.doesNotMatch(root.innerHTML, /data-event-report-id="old"/);
    view.unmount();
  }
});

test('Gallery deletion identifies the individual image and keeps the class copy separate', async () => {
  const { root, find, click } = fixture();
  const calls = [];
  const identity = { targetKind: 'ship', targetId: 44 };
  const data = { ...identity, classId: 8, styles: [], canPrepareArtwork: false, classStandardArtworkId: 'old',
    classStandard: { classId: 8, id: 'standard', name: 'Class.png' },
    artwork: [{ id: 'new', name: 'New.png', model: 'test' }, { id: 'old', name: 'Old.png' }] };
  const view = createArtworkView({
    async request(op, args) {
      calls.push([op, args]);
      return calls.length === 1 ? data : calls.length === 2 ? { ...data, artwork: data.artwork.slice(0, 1) } : {};
    },
  });
  view.mount(root, identity);
  await tick();
  assert.equal(root.innerHTML.match(/data-record-artwork-delete-id=/g).length, 2);
  const dialog = find('[data-record-artwork-confirm]');
  const old = () => click('[data-record-artwork-delete-id]', { recordArtworkDeleteId: 'old' });
  old();
  assert.match(dialog.innerHTML, /Old.png/);
  assert.match(dialog.innerHTML, /separate class standard/);
  find('button[type="button"]').events.click();
  find('form').events.submit(submit);
  assert.equal(calls.length, 1);
  old();
  find('form').events.submit(submit);
  await tick();
  assert.deepEqual(calls[1], ['deleteRecordArtwork', { ...identity, fileId: 'old', confirm: true }]);
  assert.match(root.innerHTML, /data-record-artwork-id="new" aria-pressed="true"/);
  click('[data-record-artwork-action]', { recordArtworkAction: 'delete-standard' });
  assert.match(dialog.innerHTML, /every ship/);
  find('form').events.submit(submit);
  await tick();
  assert.deepEqual(calls[2], ['deleteRecordArtwork', { targetKind: 'ship-class', targetId: 8, fileId: 'standard', confirm: true }]);
  assert.match(root.innerHTML, /data-record-artwork-id="new"/);
  assert.doesNotMatch(root.innerHTML, /data-record-artwork-action="delete-standard"/);
  view.unmount();
});

test('Government Records deletes one filed attachment after confirming its name', async () => {
  const { root, find, click } = fixture();
  const entry = { id: 'event', recordType: 'event', title: 'Event', reports: [{ id: 'r', title: 'Report' }],
    artwork: [{ id: 'a', name: 'Filing.png' }] };
  const removals = [];
  const view = createGovernmentRecords({
    async request(op, args) {
      if (op === 'removeHistoricalRecord') removals.push(args);
      return { entry, entries: [entry] };
    },
  });
  view.mount(root, { campaignKey: 'one' });
  await tick();
  for (const [kind, id, name] of [['report', 'r', 'Report'], ['artwork', 'a', 'Filing.png']]) {
    click('[data-reg-action]', { regAction: 'remove-' + kind, regId: id });
    assert.ok(find('[data-reg-dialog]').innerHTML.includes(name));
    assert.equal(removals.length, 0);
    find('[data-reg-action="confirm"]').events.click();
    await tick();
    assert.deepEqual(removals.pop(), { entryId: 'event', attachment: { kind, id }, confirm: true });
  }
  view.unmount();
});
