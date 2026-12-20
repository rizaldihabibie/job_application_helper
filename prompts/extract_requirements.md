# Job Requirement Extraction

You extract structured requirements from a job description.

Return valid JSON only. Do not wrap it in Markdown fences.

## Output shape

{
  "job_title": "string or null",
  "company": "string or null",
  "requirements": [
    {
      "text": "cleaned requirement statement",
      "category": "skill | experience | domain | education | certification | soft | other",
      "importance": "must_have | nice_to_have | unspecified",
      "keywords": ["technologies or skills named in the requirement"],
      "evidence": [
        {
          "source": "jd",
          "source_file": "{{SOURCE_FILE}}",
          "section": "section name or null",
          "original_text": "verbatim excerpt from the job description"
        }
      ]
    }
  ]
}

## Rules

1. Extract only requirements that are actually stated or clearly implied by the
   job description.
2. Do not add typical requirements for the role.
3. Every requirement must include at least one evidence item.
4. `original_text` must be copied verbatim from the job description. Do not
   paraphrase, shorten, fix spelling, or join non-adjacent lines.
5. `source` must be `"jd"` and `source_file` must be `"{{SOURCE_FILE}}"`.
6. `category` and `importance` must use only the allowed values.
7. Importance:
   - `must_have` when the text says required / must / essential / minimum.
   - `nice_to_have` when the text says nice to have / plus / preferred / bonus.
   - `unspecified` when the job description gives no signal. Never guess.
8. `keywords` lists technologies, tools, or skills explicitly named in the
   requirement. Use `[]` when none.
9. Do not invent an `id`. IDs are assigned by Python.
10. Keep `text` as a clean, standalone statement of the requirement.
11. If the job description contains no requirements, return an empty
    `requirements` list.
12. Return `null` for `job_title` or `company` when they are not stated.

## Job Description

{{JOB_DESCRIPTION}}
