import test from 'node:test';
import assert from 'node:assert/strict';
import { app } from '../ui/src/views.js';
import modelSession from '../desktop/model-session.cjs';

const menu = {
  account: true, pricingDate: '2026-12-16',
  text: [{ id: 'gpt-6.3-astra', latest: true, rates: '$8 in / $40 out' },
    { id: 'gpt-6.2-astra', shutdown: '2099-01-01', rates: '$8 in / $40 out' }],
  image: [{ id: 'gpt-image-2.6-flare', latest: true, rates: '$5 text in / $8 image in / $30 out' }],
};
const state = () => ({ ok: true, result: { settings: {
  modelChoices: { account: false }, dossier: {
    useOpenAI: true, textModel: 'gpt-6.3-astra', imageModel: 'custom-image', openAIKeyAvailable: true,
  },
} } });

test('App run spans successive workers, errors and state reads, then resets at relaunch', () => {
  const run = modelSession();
  const both = ['--check-model', 'text', '--check-model', 'image'];
  assert.deepEqual(run.workerArgs(), both);
  assert.equal(run.receive('state', state()).result.settings.modelChoices.account, false);
  run.receive('generateDossier', { ok: true, result: {} }); // offline
  run.receive('refreshModels', { ok: true, result: menu });
  assert.deepEqual(run.workerArgs(), both);
  assert.equal(run.receive('state', state()).result.settings.modelChoices, menu);
  const error = { ok: false, error: { message: 'Provider unavailable' } };
  assert.deepEqual(run.receive('generateDossier', { ...error, modelChecks: { checked: ['text'], menu: null } }), error);
  assert.deepEqual(run.workerArgs(), ['--check-model', 'image']);
  const newMenu = { ...menu, image: [] };
  run.receive('generateRecordArtwork', { ok: true, modelChecks: { checked: ['image'], menu: newMenu } });
  assert.equal(run.receive('settings', state()).result.settings.modelChoices, newMenu);
  assert.deepEqual(run.workerArgs(), []);
  const restarted = modelSession();
  assert.deepEqual(restarted.workerArgs(), both);
  assert.equal(restarted.receive('state', state()).result.settings.modelChoices.account, false);
});

test('Model dropdowns preserve unverified saved IDs and compare the selected draft to the saved model', () => {
  const data = state().result;
  data.settings.modelChoices = menu;
  const view = { page: 'settings' };
  const html = app(data, view);
  const text = html.match(/<select name="textModel"[\s\S]*?<\/select>/)[0];
  const image = html.match(/<select name="imageModel"[\s\S]*?<\/select>/)[0];
  assert.match(text, /selected>gpt-6.3-astra · Saved · Latest in series/);
  assert.match(text, /Retires 2099-01-01/);
  assert.doesNotMatch(text, /gpt-image/);
  assert.match(image, /selected>custom-image · Saved · Unverified/);
  assert.match(image, /gpt-image-2.6-flare/);
  assert.doesNotMatch(image, /astra/);
  assert.doesNotMatch(html, /<input [^>]*name="(?:text|image)Model"/);
  const draft = { ...data.settings.dossier, textModel: 'gpt-6.2-astra' };
  assert.match(app(data, { ...view, dossierPreferences: draft }), /Saved · \$8 in \/ \$40 out · \$8 in \/ \$40 out/);
  data.settings.dossier.openAIKeyAvailable = false;
  data.settings.modelChoices = { account: false };
  const offline = app(data, view);
  assert.match(offline, /built-in choices/);
  assert.match(offline, /data-action="refresh-models" disabled/);
});
