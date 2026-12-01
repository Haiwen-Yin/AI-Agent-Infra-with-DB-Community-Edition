import test from 'node:test';
import assert from 'node:assert/strict';
import { mentionQuery, commandDraft, commandPlaceholder, commandQuery, rebaseMentions, selectedMentionIds, hasCommandPlaceholders } from './channelCompletion.ts';

test('mention completion follows caret and supports spaced names', () => {
  assert.deepEqual(mentionQuery('请 @Hermes Agent 看一下', 15), {start:2,end:15,query:'hermes agent'});
  assert.equal(mentionQuery('name@example.com', 16), null);
});
test('commands stop completing once arguments start', () => {
  assert.equal(commandQuery('/'), '');
  assert.equal(commandQuery('/plat'), '');
  assert.equal(commandQuery('/platform 健康'), '健康');
  assert.equal(commandQuery('/platform AGENT_DRAIN node1 '), null);
  assert.equal(commandQuery('/please'), null);
});
test('same-name mentions preserve only selected principal and reject revoked members', () => {
  const m = [{start:0,end:4,label:'@Sam',principalId:'sam-2'}];
  assert.deepEqual(selectedMentionIds('@Sam hi', m, new Set(['sam-1','sam-2'])), ['sam-2']);
  assert.deepEqual(selectedMentionIds('@Sam hi', m, new Set(['sam-1'])), []);
  assert.deepEqual(selectedMentionIds('@Samuel hi', m, new Set(['sam-2'])), []);
});
test('editing mention invalidates identity; editing elsewhere rebases it', () => {
  const m = [{start:3,end:7,label:'@Sam',principalId:'sam-2'}];
  assert.deepEqual(rebaseMentions('Hi @Sam !', 'Hello @Sam !', m), [{...m[0],start:6,end:10}]);
  assert.deepEqual(rebaseMentions('Hi @Sam !', 'Hi @Sarah !', m), []);
});
test('command placeholders are blocked but ordinary text stays valid', () => {
  assert.equal(hasCommandPlaceholders('/platform AGENT_DRAIN <source> <target> [reason]'), true);
  assert.equal(hasCommandPlaceholders('/platform HEALTH_READ'), false);
  assert.equal(hasCommandPlaceholders('Explain <source>'), false);
  assert.equal(hasCommandPlaceholders('  /platform HELP [COMMAND_KEY]'), true);
});
test('read command insertion drops optional arguments and preserves required inputs', () => {
  assert.equal(commandDraft('HEALTH_READ', '/platform HEALTH_READ [reason]', 'DIRECT_READ'), '/platform HEALTH_READ');
  assert.equal(commandDraft('HELP', '/platform HELP [COMMAND_KEY]', 'DIRECT_READ'), '/platform HELP');
  const diagnosis = commandDraft('AGENT_DIAGNOSIS_READ', '/platform AGENT_DIAGNOSIS_READ <agent_id> [reason]', 'DIRECT_READ');
  assert.equal(diagnosis, '/platform AGENT_DIAGNOSIS_READ <agent_id>');
  assert.equal(commandPlaceholder(diagnosis)?.[0], '<agent_id>');
  const proposal = '/platform NODE_VALIDATE <node_id> <reason>';
  assert.equal(commandDraft('NODE_VALIDATE', proposal, 'PROPOSAL_ONLY'), proposal);
  assert.equal(commandDraft('HELP', null, 'DIRECT_READ'), '/platform HELP');
});
test('deleting one of identical names never transfers identity to its twin', () => {
  const m=[{start:0,end:4,label:'@Sam',principalId:'sam-1'},{start:5,end:9,label:'@Sam',principalId:'sam-2'}];
  assert.deepEqual(rebaseMentions('@Sam @Sam ', '@Sam ', m), []);
});
