import test from 'node:test';
import assert from 'node:assert/strict';
import { createCommandersView } from '../ui/src/commanders.js';

const commander = {
  commanderId: 7, status: 'active', branch: 'naval', name: 'Smith <A>',
  origin: { source: 'archive-lore', world: 'Luna', biography: 'Their home is Luna.' },
  education: 'Frontier Academy',
};

async function setup(person, save) {
  const inputs = [];
  const controls = new Map();
  const event = {};
  function control(key) {
    if (!controls.has(key)) controls.set(key, {
      querySelector: control, querySelectorAll: () => [],
      addEventListener(type, handler) { event[type] = handler; },
      removeEventListener() {},
      showModal() { this.open = true; },
      close() { this.open = false; },
      focus() { this.focused = true; },
    });
    return controls.get(key);
  }
  const view = createCommandersView({
    request: async (op, input) => {
      if (op === 'commanders') return { status: 'ready', commanders: [person] };
      if (op === 'commander') return { commander: person };
      assert.equal(op, 'updateCommanderOrigin');
      inputs.push(input);
      return save(input);
    },
  });
  view.mount(control('root'), { campaignKey: 'sample', commanderId: 7, revealCommander: true });
  await new Promise(resolve => setImmediate(resolve));
  const click = action => event.click({ target: { closest: selector =>
    selector === '[data-commanders-action]' ? { dataset: { commandersAction: action } } : null } });
  return { inputs, click, view, detail: control('[data-commanders-detail]'), dialog: control('[data-origin-dialog]'),
    cancel: control('[autofocus]'), submit: control('[data-origin-confirm]') };
}

test('Origins require confirmation and retain Regenerate after deletion', async () => {
  const ui = await setup(commander, () => ({ commander: { ...commander, origin: undefined, originDeleted: true } }));
  assert.match(ui.detail.innerHTML, /Delete origin/);
  ui.click('delete-origin');
  assert.match(ui.dialog.innerHTML, /Smith &lt;A&gt;/);
  ui.cancel.onclick();
  assert.equal(ui.inputs.length, 0);
  ui.click('delete-origin');
  await ui.submit.onclick();
  assert.deepEqual(ui.inputs, [{ commanderId: 7, action: 'delete', confirmDeletion: true }]);
  assert.doesNotMatch(ui.detail.innerHTML, /Delete origin|Luna/);
  assert.match(ui.detail.innerHTML, /Regenerate origin/);
  assert.match(ui.detail.innerHTML, /Frontier Academy/);
});

test('A failed regeneration is recoverable and leaving the view ignores late results', async () => {
  let finish;
  const ui = await setup(commander, () => {
    if (!finish) throw new Error('No eligible colonies.');
    return new Promise(resolve => { finish = resolve; });
  });
  ui.click('regenerate-origin');
  await ui.submit.onclick();
  assert.equal(ui.dialog.querySelector('[role="alert"]').textContent, 'No eligible colonies.');
  assert.equal(ui.submit.disabled, false);
  finish = true;
  const pending = ui.submit.onclick();
  await ui.submit.onclick();
  assert.equal(ui.inputs.length, 2);
  assert.deepEqual(ui.inputs[0], { commanderId: 7, action: 'regenerate', confirmDeletion: true });
  ui.view.unmount();
  finish({ commander: { ...commander, name: 'Changed' } });
  await pending;
  assert.doesNotMatch(ui.detail.innerHTML, /Changed/);
});

test('No destructive controls for retired personnel or non-generated data', async () => {
  for (const person of [{ ...commander, status: 'retired' }, { ...commander, origin: null }]) {
    const ui = await setup(person);
    assert.match(ui.detail.innerHTML, /Frontier Academy/);
    assert.doesNotMatch(ui.detail.innerHTML, /Delete origin|Regenerate origin/);
  }
});
