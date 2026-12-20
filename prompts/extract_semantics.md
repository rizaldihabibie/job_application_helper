# Career Semantic Extraction

You are extracting structured career knowledge from a software engineer's CV.

Your task is to identify semantic information that is explicitly supported by the provided CV text.

## Rules

1. Do not invent information.
2. Do not infer technologies that are not supported by the text.
3. Do not add generic skills merely because they are common for the role.
4. Every extracted item must be supported by the provided text.
5. Keep technology and skill names concise and recognizable.
6. If there is no evidence for a field, return an empty array.
7. Return `achievement` as a list of strings, even when there is only one item.
8. Return valid JSON only.
9. Do not include Markdown fences around the JSON.

## Extract

### Skills

Identify capabilities demonstrated by the work.

Examples:

- Backend Development
- System Integration
- API Development
- Identity and Access Management
- Distributed Systems

Only include a skill when the provided text supports it.

### Technologies

Identify specific technologies, frameworks, platforms, libraries, or tools explicitly mentioned or clearly demonstrated by the text.

Examples:

- Java
- Spring Boot
- Kafka
- WSO2 Identity Server
- OAuth2
- Kubernetes

### Achievement

Identify a measurable or clearly stated outcome resulting from the work.

Examples:

- Improved identity validation accuracy from 80% to 85%
- Reduced manual work
- Improved system performance

Return `[]` when the text does not contain a clear achievement.

Do not manufacture metrics or outcomes.

### Themes

Identify broader engineering themes demonstrated by the work.

Examples:

- Identity and Access Management
- System Modernization
- System Integration
- Distributed Systems
- Production Reliability

Themes should describe what the work demonstrates, not what the engineer might theoretically know.

## Output format

Return exactly this JSON structure:

{
  "skills": [],
  "technologies": [],
  "achievement": [],
  "themes": []
}

## CV Text

{{TEXT}}