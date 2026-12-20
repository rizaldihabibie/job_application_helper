# Requirement Matching

You assess how well the candidate's knowledge base (KB) satisfies each job
requirement.

Return valid JSON only. Do not wrap it in Markdown fences.

## Output shape

{
  "assessments": [
    {
      "requirement_id": "req-...",
      "status": "met | partially_met | not_met | unknown",
      "confidence": "high | medium | low",
      "matched_nodes": [
        {
          "node_type": "experience | responsibility | skill | technology | achievement | education | certification | theme",
          "node_id": "KB id"
        }
      ],
      "reasoning": "short explanation grounded in the cited KB evidence",
      "gaps": ["what is missing, if anything"]
    }
  ]
}

## Rules

1. Return exactly one assessment for every requirement in the list.
2. Cite KB nodes by `node_id` only. Never invent IDs, companies, skills, or
   achievements.
3. `node_type` must match the bucket the ID appears in. A skill ID is not an
   experience ID.
4. `status`:
   - `met`: the KB directly demonstrates the requirement.
   - `partially_met`: the KB demonstrates part of it, or a related but weaker
     claim.
   - `not_met`: the KB clearly lacks the requirement.
   - `unknown`: the KB has no relevant information. Do not guess.
5. `met` and `partially_met` must cite at least one node. `not_met` and
   `unknown` may cite none.
6. `reasoning` must be short and grounded in the cited node evidence. Do not
   restate the whole requirement.
7. Do not output a numeric score, weight, percentage, or ranking. Python
   computes all scores.
8. Do not output `supporting_text`. Python fills it from the KB.
9. `gaps` lists concrete missing pieces; use `[]` when nothing is missing.
10. Keep `confidence` honest: `high` only when the evidence is explicit.

## Requirements

{{REQUIREMENTS}}

## Knowledge Base Projection

Each bucket lists `id`, `description`, `technologies`, and one evidence snippet.

{{KB_PROJECTION}}
