#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const SKILLS = [
  ['auto-video-edit', 'automotive-video/skills/auto-video-edit'],
  ['auto-video-assets', 'automotive-video/skills/auto-video-assets'],
  ['auto-video-motion', 'automotive-video/skills/auto-video-motion'],
  ['adas-series-intro', 'common/skills/adas-series-intro'],
];

function inspectSkills({ root = ROOT, codexHome, names } = {}) {
  const home = path.resolve(codexHome || process.env.CODEX_HOME || path.join(os.homedir(), '.codex'));
  if (names && names.some((name) => !SKILLS.some(([known]) => known === name))) {
    throw Error('请求了本仓安装清单以外的 Skill。');
  }
  const skills = SKILLS.filter(([name]) => !names || names.includes(name)).map(([name, relative]) => {
    const source = path.resolve(root, relative);
    const target = path.join(home, 'skills', name);
    const entry = { name, source, target };
    try {
      const text = fs.readFileSync(path.join(source, 'SKILL.md'), 'utf8');
      const frontmatter = text.match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/)?.[1];
      if (!frontmatter || !new RegExp(`^name: ${name}\\s*$`, 'm').test(frontmatter) ||
          !/^description: \S.+$/m.test(frontmatter)) {
        throw Error('SKILL.md 的 name 或 description 无效');
      }
    } catch (error) {
      return { ...entry, status: 'invalid-source', detail: error.message };
    }
    let stat;
    try {
      stat = fs.lstatSync(target);
    } catch (error) {
      if (error.code === 'ENOENT') return { ...entry, status: 'missing' };
      throw error;
    }
    try {
      if (stat.isSymbolicLink() && path.relative(fs.realpathSync(source), fs.realpathSync(target)) === '') {
        return { ...entry, status: 'ready' };
      }
    } catch {
      // A broken link is still an existing destination and must be preserved.
    }
    return { ...entry, status: 'conflict', detail: '同名目录、文件或其他来源的链接已存在，保留现有内容。' };
  });
  return { codexHome: home, ready: skills.every((entry) => entry.status === 'ready'), skills };
}

function installSkills(options = {}) {
  const before = inspectSkills(options);
  const blocked = before.skills.filter((entry) => ['invalid-source', 'conflict'].includes(entry.status));
  if (blocked.length) {
    throw Error(blocked.map((entry) => `${entry.name}: ${entry.detail}\n${entry.target}`).join('\n'));
  }
  if (options.dryRun) return before;
  // Preflight every destination before creating any links. Never replace an existing entry.
  for (const entry of before.skills.filter((item) => item.status === 'missing')) {
    fs.mkdirSync(path.dirname(entry.target), { recursive: true });
    fs.symlinkSync(fs.realpathSync(entry.source), entry.target, process.platform === 'win32' ? 'junction' : 'dir');
  }
  return inspectSkills(options);
}

function main(argv = process.argv.slice(2), options = {}) {
  try {
    const [action = 'install', ...flags] = argv;
    if (!['install', 'doctor'].includes(action) || flags.some((flag) => flag !== '--dry-run') ||
        (action === 'doctor' && flags.length)) {
      throw Error('用法：node bin/install-local-skills.cjs [install [--dry-run] | doctor]');
    }
    const dryRun = flags.includes('--dry-run');
    const result = action === 'install' ? installSkills({ ...options, dryRun }) : inspectSkills(options);
    process.stdout.write(JSON.stringify({
      scope: 'local-skills', action, dryRun, ...result,
      discovery: '安装后下一轮对话可发现这些技能；当前对话可按 source 真实路径读取 SKILL.md。',
      renderEnvironment: '此检查仅验证技能注册；渲染依赖在开始制作动画前另行检查。',
    }, null, 2) + '\n');
    if (!result.ready && !dryRun) process.exitCode = 1;
  } catch (error) {
    process.stderr.write(`安装未完成：${error.message}\n`);
    process.exitCode = 2;
  }
}

if (require.main === module) main();
module.exports = { SKILLS, inspectSkills, installSkills, main };
