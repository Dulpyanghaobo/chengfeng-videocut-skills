'use strict';

const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { SKILLS, inspectSkills, installSkills } = require('../bin/install-local-skills.cjs');

const ROOT = path.resolve(__dirname, '..');
const CLI = path.join(ROOT, 'bin/install-local-skills.cjs');

function fixture(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'animation-skills-'));
  // Removing a directory link removes the link, not its source tree.
  t.after(() => {
    assert.equal(path.relative(os.tmpdir(), path.dirname(dir)), '');
    assert.ok(path.basename(dir).startsWith('animation-skills-'));
    fs.rmSync(dir, { recursive: true, force: true });
  });
  const root = path.join(dir, 'source repository');
  const codexHome = path.join(dir, 'codex home');
  for (const [name, relative] of SKILLS) {
    const source = path.join(root, relative);
    fs.mkdirSync(source, { recursive: true });
    fs.writeFileSync(path.join(source, 'SKILL.md'), `---\nname: ${name}\ndescription: Test animation skill.\n---\n`);
  }
  return { root, codexHome };
}

function cli(args, codexHome, entry = CLI) {
  return spawnSync(process.execPath, [entry, ...args], {
    env: { ...process.env, CODEX_HOME: codexHome }, encoding: 'utf8',
  });
}

test('dry run is read-only and doctor reports missing registrations', (t) => {
  const options = fixture(t);
  const dryRun = cli(['install', '--dry-run'], options.codexHome);
  assert.equal(dryRun.status, 0, dryRun.stderr);
  assert.equal(JSON.parse(dryRun.stdout).ready, false);
  assert.equal(fs.existsSync(options.codexHome), false);
  const doctor = cli(['doctor'], options.codexHome);
  assert.equal(doctor.status, 1);
  assert.ok(JSON.parse(doctor.stdout).skills.every((entry) => entry.status === 'missing'));
  assert.equal(fs.existsSync(options.codexHome), false);
});

test('registration is repeatable and source updates remain visible through installed links', (t) => {
  const options = fixture(t);
  const first = installSkills(options);
  assert.equal(first.ready, true);
  assert.equal(first.skills.length, 4);
  for (const entry of first.skills) {
    assert.ok(fs.lstatSync(entry.target).isSymbolicLink());
    assert.equal(fs.realpathSync(entry.target), fs.realpathSync(entry.source));
  }
  const entry = first.skills[0];
  fs.appendFileSync(path.join(entry.source, 'SKILL.md'), 'Updated instructions\n');
  assert.match(fs.readFileSync(path.join(entry.target, 'SKILL.md'), 'utf8'), /Updated instructions/);
  assert.deepEqual(installSkills(options), inspectSkills(options));
});

test('a conflicting later skill prevents all new registrations and preserves existing content', (t) => {
  const options = fixture(t);
  const target = path.join(options.codexHome, 'skills', 'adas-series-intro');
  fs.mkdirSync(target, { recursive: true });
  fs.writeFileSync(path.join(target, 'keep.txt'), 'user content');
  assert.throws(() => installSkills(options), /adas-series-intro/);
  assert.equal(fs.readFileSync(path.join(target, 'keep.txt'), 'utf8'), 'user content');
  assert.equal(fs.existsSync(path.join(options.codexHome, 'skills', 'auto-video-edit')), false);
});

test('broken links and other-source links are preserved as conflicts', (t) => {
  const options = fixture(t);
  const other = path.join(options.root, 'other-source');
  fs.mkdirSync(other);
  fs.mkdirSync(path.join(options.codexHome, 'skills'), { recursive: true });
  const target = path.join(options.codexHome, 'skills', 'auto-video-motion');
  const type = process.platform === 'win32' ? 'junction' : 'dir';
  fs.symlinkSync(other, target, type);
  assert.throws(() => installSkills(options), /auto-video-motion/);
  fs.rmdirSync(other);
  assert.equal(fs.existsSync(target), false);
  assert.throws(() => installSkills(options), /auto-video-motion/);
  assert.ok(fs.lstatSync(target).isSymbolicLink());
});

test('a missing or malformed skill source fails before creating the Codex directory', (t) => {
  const options = fixture(t);
  const skill = path.join(options.root, 'common/skills/adas-series-intro/SKILL.md');
  fs.writeFileSync(skill, '---\nname: incorrect\ndescription: Wrong skill.\n---\n');
  assert.throws(() => installSkills(options), /adas-series-intro/);
  fs.unlinkSync(skill);
  assert.throws(() => installSkills(options), /adas-series-intro/);
  assert.equal(fs.existsSync(options.codexHome), false);
});

test('real checkout installs all four skills with their shared references reachable', (t) => {
  const { codexHome } = fixture(t);
  const installed = cli(['install'], codexHome);
  assert.equal(installed.status, 0, installed.stderr);
  assert.deepEqual(JSON.parse(installed.stdout).skills.map((entry) => entry.name).sort(), [
    'adas-series-intro', 'auto-video-assets', 'auto-video-edit', 'auto-video-motion',
  ]);
  const doctor = cli(['doctor'], codexHome);
  assert.equal(doctor.status, 0, doctor.stderr);
  for (const entry of JSON.parse(doctor.stdout).skills) {
    const real = fs.realpathSync(entry.target);
    const references = entry.name === 'adas-series-intro' ? 'references/configuration.md' : '../../references/components.md';
    assert.ok(fs.statSync(path.resolve(real, references)).isFile());
  }
  assert.equal(cli(['install'], codexHome).status, 0);
});

test('automotive entry works without importing render dependencies and registers only its three skills', (t) => {
  const { codexHome } = fixture(t);
  const entry = path.join(ROOT, 'automotive-video/bin/install-skills.mjs');
  const result = cli([], codexHome, entry);
  assert.equal(result.status, 0, result.stderr);
  assert.equal(JSON.parse(result.stdout).skills.length, 3);
  assert.equal(fs.existsSync(path.join(codexHome, 'skills', 'adas-series-intro')), false);
  assert.equal(cli(['doctor'], codexHome, entry).status, 0);
});

test('unknown arguments fail without creating registrations', (t) => {
  const { codexHome } = fixture(t);
  for (const args of [['--force'], ['install', '--force'], ['doctor', '--dry-run']]) {
    const result = cli(args, codexHome);
    assert.equal(result.status, 2);
    assert.match(result.stderr, /用法/);
    assert.equal(fs.existsSync(codexHome), false);
  }
});
