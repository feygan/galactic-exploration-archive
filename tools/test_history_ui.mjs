import test from 'node:test';
import assert from 'node:assert/strict';
import { setImmediate as flush } from 'node:timers/promises';
import { createHistoryView } from '../ui/src/history.js';

test('Delete milestone is limited to player entries and waits for confirmation', async () => {
  const manual = { id: 'mine', kind: 'milestone', provenance: 'manual', title: 'First <chart>' };
  const discovery = { id: 'aurora', kind: 'discovery', provenance: 'aurora-discovery', title: 'System mapped' };
  const deleted = [];
  const dialog = { dataset: {}, showModal() { this.open = true; }, close() { this.open = false; } };
  const root = {
    ownerDocument: {},
    addEventListener(name, fn) { this[name] = fn; },
    querySelector(selector) { return selector === '[data-history-delete]' ? dialog : null; },
  };
  const view = createHistoryView({ request: async (op, payload) => {
    if (op === 'deleteMilestone') {
      deleted.push(payload);
      return { removed: true };
    }
    assert.equal(op, 'history');
    const items = deleted.length ? [discovery] : [discovery, manual];
    return { categories: [], systems: [], snapshots: [], items,
      pagination: { ...payload.pagination, pageSize: 24, total: items.length } };
  } });
  const click = (historyAction, historyId = 'mine') =>
    root.click({ target: { closest: () => ({ dataset: { historyAction, historyId } }) } });
  view.mount(root, { milestoneId: 'mine' });
  await flush();
  assert.match(root.innerHTML, /data-history-action="delete" data-history-id="mine"/);
  assert.doesNotMatch(root.innerHTML, /data-history-action="delete" data-history-id="aurora"/);
  click('delete', 'aurora');
  assert.ok(!dialog.open);
  click('delete');
  assert.equal(dialog.open, true);
  assert.match(dialog.innerHTML, /First &lt;chart&gt;/);
  click('keep');
  click('confirm-delete');
  assert.deepEqual(deleted, []);
  click('delete');
  click('confirm-delete');
  await flush();
  assert.deepEqual(deleted, [{ milestoneId: 'mine', confirmDeletion: true }]);
  assert.match(root.innerHTML, /Milestone deleted\./);
  assert.doesNotMatch(root.innerHTML, /data-history-action="delete"/);
  assert.match(root.innerHTML, /System mapped/);
});
