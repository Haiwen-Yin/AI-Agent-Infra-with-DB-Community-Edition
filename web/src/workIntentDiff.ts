type Row = Record<string, any>;
type Criterion = { criterion_id: string; description: string; verification: string };

function criteria(items: Criterion[]) {
  const result = new Map<string, Criterion>();
  for (const item of items) {
    if (!item.criterion_id || result.has(item.criterion_id) ||
        typeof item.description !== "string" || typeof item.verification !== "string")
      throw new Error("Invalid criterion");
    result.set(item.criterion_id, item);
  }
  return result;
}

// A historical read includes the current contract version as well as the selected revision.
export function compareIntent(current: Row, original: Row) {
  if (!current.work_contract_id || !current.security_domain_id ||
      original.work_contract_id !== current.work_contract_id ||
      original.security_domain_id !== current.security_domain_id ||
      !Number.isInteger(current.version) || current.version < 1 ||
      current.revision_no !== current.version || original.revision_no !== 1 ||
      original.version !== current.version) throw new Error("Inconsistent work revisions");
  for (const row of [current, original]) {
    if (typeof row.content?.objective !== "string" || !row.content.objective.trim() ||
        !Array.isArray(row.content.criteria) || !row.content.criteria.length ||
        !Array.isArray(row.content.constraints) ||
        !row.content.constraints.every((s: unknown) => typeof s === "string"))
      throw new Error("Incomplete revision");
  }
  const before = criteria(original.content.criteria), after = criteria(current.content.criteria);
  const changes = [...new Set([...before.keys(), ...after.keys()])].map(id => {
    const a = before.get(id), b = after.get(id);
    const kind = !a ? "added" : !b ? "removed" :
      a.description !== b.description || a.verification !== b.verification ? "changed" : "same";
    return {id, before:a, after:b, kind} as const;
  });
  return {
    original: original.content,
    objectiveChanged: original.content.objective !== current.content.objective,
    constraintsChanged: JSON.stringify(original.content.constraints) !== JSON.stringify(current.content.constraints),
    changes
  };
}
