# Tailor Moon — Project Roadmap

## Goal

Build a Python API that accepts a base CV in PDF and a job description, then produces:

1. A standardized Career Knowledge Base in JSON.
2. An explainable job-match score with strengths and gaps.
3. A tailored CV in PDF.

## Architecture

1. **Input:** Reuse `extract_cv_text.py` to extract raw CV text. Accept job descriptions as pasted text or `.txt` files.
2. **Knowledge Base:** Use AI to map variable CV formats into a standardized schema. Preserve source evidence. Knowledge base model example
```
[
    {
  "company": "POS Malaysia",
  "title": "Fullstack Software Developer",
  "start_date": "Nov 2024",
  "end_date": "Present",
  "location": "Remote, Indonesia",
  "responsibilities": [
    {
      "id": "pos-malaysia-1",
      "description": "Maintained and enhanced enterprise integration services built on Apache Camel (ESB), supporting communication between multiple internal systems.",
      "evidence": [
        {
          "source": "cv",
          "source_file": "cv_normalized.txt",
          "original_text": "● Maintained and enhanced enterprise integration services built on Apache Camel (ESB), supporting communication between multiple internal systems."
        }
      ]
    },
    {
      "id": "pos-malaysia-2",
      "description": "Developed and maintained backend services for a vehicle tax and insurance renewal platform, enabling users to extend registrations through web-based applications.",
      "evidence": [
        {
          "source": "cv",
          "source_file": "cv_normalized.txt",
          "original_text": "● Developed and maintained backend services for a vehicle tax and insurance renewal platform, enabling users to extend registrations through web-based applications."
        }
      ]
    },
    {
      "id": "pos-malaysia-3",
      "description": "Managed and customized an enterprise social platform (open-source, similar to eXo Platform), including integrating Keycloak for authentication and access control.",
      "evidence": [
        {
          "source": "cv",
          "source_file": "cv_normalized.txt",
          "original_text": "● Managed and customized an enterprise social platform (open-source, similar to eXo Platform), including integrating Keycloak for authentication and access control."
        }
      ]
    },
    {
      "id": "pos-malaysia-4",
      "description": "Led the implementation and deep customization of WSO2 Identity Server (v7) as a centralized OAuth2 / identity provider across applications, standardizing authentication and authorization.",
      "evidence": [
        {
          "source": "cv",
          "source_file": "cv_normalized.txt",
          "original_text": "● Led the implementation and deep customization of WSO2 Identity Server (v7) as a centralized OAuth2 / identity provider across applications, standardizing authentication and authorization."
        }
      ]
    },
    {
      "id": "pos-malaysia-5",
      "description": "Built a custom user registration portal (Vue.js + Go) integrated with WSO2, enabling seamless onboarding and identity management for internal and external users.",
      "evidence": [
        {
          "source": "cv",
          "source_file": "cv_normalized.txt",
          "original_text": "● Built a custom user registration portal (Vue.js + Go) integrated with WSO2, enabling seamless onboarding and identity management for internal and external users."
        }
      ]
    },
    {
      "id": "pos-malaysia-6",
      "description": "Initiated and contributed to the migration of integration services from Apache Camel (Java) to Go, improving system performance, simplifying architecture, and reducing operational overhead.",
      "evidence": [
        {
          "source": "cv",
          "source_file": "cv_normalized.txt",
          "original_text": "● Initiated and contributed to the migration of integration services from Apache Camel (Java) to Go, improving system performance, simplifying architecture, and reducing operational overhead."
        }
      ]
    }
  ],
  "technologies": [
    "Java",
    "Go",
    "SpringBoot",
    "Apache Camel",
    "WSO2",
    "Vue.js",
    "AWS",
    "Keycloak",
    "Exo Platform",
    "GitLab",
    "New Relic"
  ]
}
]
```
3. **Job Matching:** Use AI to interpret requirements and identify supporting evidence. Use Python to calculate the final score.
4. **CV Generation:** Use AI to select and rewrite relevant verified experience. Use Python to render and validate the document.
5. **Review:** Validate evidence, accuracy, scoring, and PDF readability.

## Development phases

* Phase 0: Audit existing scripts and artifacts.
* Phase 1: Finalize the Knowledge Base schema and AI extraction.
* Phase 2: Extract job requirements and implement explainable matching.
* Phase 3: Generate and validate tailored CVs.
* Phase 4: Integrate the pipeline into an API.

## Design principles

* AI interprets meaning; Python enforces structure and arithmetic.
* Every career claim must be traceable to source evidence.
* Never invent skills, achievements, metrics, dates, or employers.
* Keep scoring independent of CV generation.
* Make AI model selection configurable.
* Use free OpenCode models where currently available and permitted.
* Preserve the original CV and Knowledge Base.
* Use a controlled template for the initial PDF output rather than promising exact reconstruction of arbitrary PDF layouts.

## Deliverables

* `01_PLAN_KNOWLEDGE_BASE.md`
* `02_PLAN_JOB_MATCHING.md`
* `03_PLAN_TAILORED_CV.md`
* `04_MODELS_AND_EVALUATION.md`

## Definition of done

Given a CV PDF and a job description, Tailor Moon generates a validated Knowledge Base, a transparent match report, and a factually supported tailored CV.
