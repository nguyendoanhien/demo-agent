---
name: inspect-production-run
description: Inspect recorded run evidence read-only and report request ids, stop reasons, token usage and cost.
allowed-tools: Read, Grep, Glob
---

# Inspect a production run

1. List the newest artifacts under `backend/data/` with Glob.
2. Read the selected run artifact and locate its request ids.
3. Report, for each request: the stop reason, content block types, token usage
   fields and any recorded cost.
4. State which failure class fits: request failed, stopped early, tool failed,
   valid but wrong, or healthy.
5. Do not edit files. Do not invent values that are absent from the artifact.
