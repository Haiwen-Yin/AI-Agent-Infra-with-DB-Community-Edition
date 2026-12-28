# Task lineage

Read the evidence graph of one authorized task. Supply its task ID and use the
returned root, nodes and edges to explain how the work progressed. When
limit_reached is true, label the answer as partial. Keep the result in the
requesting task. Do not infer relationships from missing or inaccessible nodes.

The host requires tasks.read and graphs.read in the current Agent domain.
The gateway checks access on every read. This Skill has no local executable,
database connection or independent permission grant.
