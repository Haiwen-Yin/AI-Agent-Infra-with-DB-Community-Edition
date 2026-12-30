import test from "node:test";
import assert from "node:assert/strict";
import { compareIntent } from "./workIntentDiff.ts";

const criterion = (id, verification="check") => ({criterion_id:id,description:id,verification});
const first = {work_contract_id:"w",security_domain_id:"d",version:2,revision_no:1,
  content:{objective:"A",constraints:["X"],criteria:[criterion("a"),criterion("b"),criterion("c")]}};
const current = {...first,revision_no:2,content:{objective:"B",constraints:[],
  criteria:[criterion("b"),criterion("a","second"),criterion("d")]}};

test("compares by criterion identity and includes verification changes",()=>{
  const result = compareIntent(current, first);
  assert.equal(result.objectiveChanged,true);
  assert.equal(result.constraintsChanged,true);
  assert.deepEqual(result.changes.map(c=>c.kind),["changed","same","removed","added"]);
  assert.equal(first.content.objective,"A");
});
test("v1 compares with itself",()=>{
  const value = {...first,version:1};
  const result = compareIntent(value,value);
  assert.ok(!result.objectiveChanged && !result.constraintsChanged && result.changes.every(c=>c.kind==="same"));
});
test("rejects missing history, cross-domain, stale and ambiguous records",()=>{
  for(const patch of [{work_contract_id:"other"},{security_domain_id:"elsewhere"},{version:3},{revision_no:2},
    {content:null},{content:{...first.content,criteria:[criterion("a"),criterion("a")]}}])
    assert.throws(()=>compareIntent(current,{...first,...patch}));
  assert.throws(()=>compareIntent({...current,revision_no:1},first));
});
