// Metadata compatibility only; never authorizes or dispatches a skill.
const fs = require('node:fs');
const path = require('node:path');

function findDisabledUncategorizedImports(lock, entries, readSkill) {
  if (!Array.isArray(lock) || !Array.isArray(entries)) throw Error('Invalid imported skill metadata');
  const result = new Set();
  for (const item of lock) {
    if (!item || typeof item !== 'object') continue;
    const slug = item.skill_name;
    if (typeof slug !== 'string' || !/^[a-z0-9][a-z0-9_-]*$/.test(slug)) continue;
    if (lock.filter(x => x && x.skill_name === slug).length !== 1) continue;
    if (typeof item.source_repo !== 'string' || !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(item.source_repo) || /^(aeonfun\/aeon|SorenMoussavian\/SorenOS-Aeon)$/i.test(item.source_repo)) continue;
    if (item.source_path !== `skills/${slug}/SKILL.md` || typeof item.commit_sha !== 'string' || !/^[0-9a-f]{40}$/i.test(item.commit_sha) || typeof item.pack !== 'string' || !item.pack.trim()) continue;
    const matching = entries.filter(e => e && e.name === slug);
    if (matching.length !== 1 || !Array.isArray(matching[0].keys)) continue;
    const enabled = matching[0].keys.filter(k => k.key === 'enabled');
    if (enabled.length !== 1 || enabled[0].value !== 'false') continue;
    let source;
    try { source = readSkill(slug); } catch { continue; }
    if (typeof source !== 'string') continue;
    const frontmatter = source.match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/);
    if (!frontmatter || /^\s*category\s*:/m.test(frontmatter[1])) continue;
    result.add(slug);
  }
  return result;
}

function loadDisabledUncategorizedImports(root) {
  const lockPath = path.join(root, 'skills.lock');
  if (!fs.existsSync(lockPath)) return new Set();
  const lock = JSON.parse(fs.readFileSync(lockPath, 'utf8'));
  const { collectSkillEntries } = require('./validate-config.js');
  const entries = collectSkillEntries(fs.readFileSync(path.join(root, 'aeon.yml'), 'utf8').split('\n'));
  return findDisabledUncategorizedImports(lock, entries, slug => fs.readFileSync(path.join(root, 'skills', slug, 'SKILL.md'), 'utf8'));
}

if (require.main === module) {
  const root = path.resolve(__dirname, '..');
  for (const slug of loadDisabledUncategorizedImports(root)) console.log(slug);
}
module.exports = { findDisabledUncategorizedImports, loadDisabledUncategorizedImports };
