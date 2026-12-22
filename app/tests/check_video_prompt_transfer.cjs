// Isolated checks: no app server, user data, or generation calls.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, '../ui/index.html'), 'utf8');
for (const match of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
  if (!/\bsrc=/.test(match[1]) && !/application\/json/.test(match[1])) new vm.Script(match[2]);
}
const start = html.indexOf('    root._videoPromptProjects =');
const end = html.indexOf('    root._openStage =', start);
assert.ok(start > 0 && end > start);
function setup() {
  let cards = [{ prompt: 'Existing scene', sec: 8, done: { id: 'finished' }, ref: 'keep.png' }];
  const store = {};
  let projects = {};
  const writes = [];
  const root = { _run: 'old', _studioProject: { id: 'old', name: 'Old' }, contains: () => false,
    _showStudioEditor() {}, _multi: new Set() };
  const context = { root, cfg: { mode: 'long' }, generationControls: new Map(), QUEUE: [],
    loadAll: () => projects, PKEY: 'projects', saveT: null, clearTimeout,
    localStorage: { setItem(k, value) { store[k] = value; if (k === 'projects') projects = JSON.parse(value); } },
    $$: () => cards, $: () => null, RMB: { sel: new Set() }, rmPaint() {},
    saveNow() { const p = { run: root._run, studioProject: root._studioProject, scenes: cards.slice() }; projects[p.run] = p; return p; },
    async postJSON(url, body) { writes.push(JSON.parse(JSON.stringify(body))); },
    addScene(prompt, sec) { cards.push({ prompt, sec }); }, recount() {}, refreshStates() {}, goTo(mode) { assert.equal(mode, 'long'); },
  };
  root._openRun = async run => { const p = projects[run]; if (!p) return false; root._run = run; root._studioProject = p.studioProject; cards = p.scenes.slice(); return true; };
  vm.runInNewContext(html.slice(start, end), context);
  return { root, context, writes, cards: () => cards, projects: () => projects };
}
(async () => {
  const scenes = Array.from({ length: 11 }, (_, i) => ({ prompt: `  Edited part ${i + 1}\n<Picture 2> reference.`, sec: i === 10 ? 7 : 15 }));
  let s = setup(); const original = s.cards()[0];
  await s.root._importVideoPrompts(scenes, { run: 'old' });
  assert.equal(s.cards().length, 12);
  assert.equal(s.cards()[0], original); // Completed clip and reference stay on the same card.
  assert.deepEqual(s.cards().slice(1), scenes);
  assert.equal(s.root._run, 'old');
  assert.equal(s.writes.at(-1).project.scenes.length, 12);
  s = setup();
  await s.root._importVideoPrompts(scenes, { project: { id: 'new', name: 'New' } });
  assert.deepEqual(s.cards(), scenes);
  assert.equal(s.projects().old.scenes[0].done.id, 'finished');
  assert.equal(s.root._studioProject.id, 'new');
  s = setup();
  await s.root._importVideoPrompts([{ prompt: 'Single short video', sec: 12 }], { run: 'old' });
  assert.equal(s.cards()[1].sec, 12);
  s = setup(); s.root._restoring = true;
  await assert.rejects(s.root._importVideoPrompts(scenes, { run: 'old' }), /занята/);
  assert.equal(s.cards().length, 1);
  s = setup();
  await assert.rejects(s.root._importVideoPrompts(Array(80).fill(scenes[0]), { run: 'old' }), /80/);
  assert.equal(s.cards().length, 1);
  await assert.rejects(s.root._importVideoPrompts(scenes, { run: 'missing' }), /не найден/);
  s = setup(); s.context.postJSON = async () => { throw new Error('Disk unavailable'); };
  await assert.rejects(s.root._importVideoPrompts(scenes, { project: { id: 'new' } }), /Disk/);
  assert.equal(s.root._run, 'old');
  assert.equal(s.cards().length, 1);
  console.log('PASS: inline JavaScript syntax; 11 scenes; exact edited text; append preserves cards, clips and references; isolated new project; short single scene; busy/limit/missing-project/write-failure guards.');
})().catch(error => { console.error(error); process.exitCode = 1; });
