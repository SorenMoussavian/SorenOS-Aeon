const test = require('node:test');
const assert = require('node:assert/strict');
const { findDisabledUncategorizedImports } = require('../imported-skill-metadata');

const slug = 'vendor-skill';
const valid = { skill_name: slug, source_repo: 'vendor/skill-pack', source_path: `skills/${slug}/SKILL.md`, commit_sha: 'a'.repeat(40), pack: 'Vendor pack' };
const disabled = { name: slug, keys: [{ key: 'enabled', value: 'false' }] };
const noCategory = '---\nname: vendor-skill\ndescription: example\n---\n# Skill\n';
const check = (lock = [valid], entries = [disabled], source = noCategory) => [...findDisabledUncategorizedImports(lock, entries, () => source)];

test('pinned disabled community skill with no category stays installed', () => assert.deepEqual(check(), [slug]));
test('untracked, upstream and malformed provenance cannot qualify', () => {
  for (const lock of [[], [null], [{ ...valid, source_repo: 'aeonfun/aeon' }], [{ ...valid, commit_sha: 'main' }], [{ ...valid, source_path: '../SKILL.md' }], [{ ...valid, pack: '' }], [valid, valid]]) assert.deepEqual(check(lock), []);
});
test('enabled, absent or ambiguous configuration cannot qualify', () => {
  for (const entries of [[], [{ ...disabled, keys: [{ key: 'enabled', value: 'true' }] }], [{ ...disabled, keys: [] }], [disabled, disabled], [{ ...disabled, keys: [...disabled.keys, ...disabled.keys] }]]) assert.deepEqual(check([valid], entries), []);
});
test('existing or malformed category declaration is never exempt', () => {
  for (const source of [noCategory.replace('description:', 'category: dev\ndescription:'), noCategory.replace('description:', 'metadata:\n  category: typo\ndescription:'), noCategory.replace('description:', 'category:\ndescription:'), '# missing frontmatter', '---\nname: vendor-skill']) assert.deepEqual(check([valid], [disabled], source), []);
});
test('missing skill file does not qualify', () => assert.deepEqual([...findDisabledUncategorizedImports([valid], [disabled], () => { throw Error('missing'); })], []));
test('invalid provenance document is rejected', () => assert.throws(() => findDisabledUncategorizedImports({}, [disabled], () => noCategory)));
