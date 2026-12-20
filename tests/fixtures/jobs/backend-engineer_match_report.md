# Match Report — test-candidate → backend-engineer

- **KB:** tests/fixtures/jobs/kb_min.json
- **JD:** tests/fixtures/jobs/backend-engineer.txt
- **Generated:** 2026-11-30T00:00:00Z
- **Path:** extract=ai,match=ai
- **Model (extraction):** carstenuhlig/omnicoder-2-9b:latest (ollama)
- **Model (matching):** carstenuhlig/omnicoder-2-9b:latest (ollama)

## Score

- **Overall:** 49.0 / 100 (weak)
- **Raw overall:** 65.0
- **Must-have coverage:** 0.3333
- **Must-have gate:** applied — coverage 0.3333 < 0.5; overall capped at 49.0 (raw 65.0, cap 49.0)
- **Gated:** yes

### By category

| Group | Score |
| --- | ---: |
| certification | 100.0 |
| experience | 100.0 |
| skill | 12.5 |

### By importance

| Group | Score |
| --- | ---: |
| must_have | 50.0 |
| nice_to_have | 87.5 |

## Strengths

- Build and maintain payment APIs in Go. — Built payment APIs in Go and cut latency by 30%.
- Hold an AWS certification. — AWS Certified Developer - Amazon (2021)
- Lead mobile onboarding in Kotlin for 100K+ users. — Led mobile onboarding in Kotlin for 100K+ users.
- Own PostgreSQL schema migrations with zero downtime. — Owned PostgreSQL schema migrations with zero downtime.

## Gaps

- Not met: Experience with Terraform for infrastructure as code. — No Terraform experience in the KB.
- Partially met: Deploy services on Kubernetes with Go. — No Kubernetes experience.

## Unknown

- req-must-be-authorized-to-work-in-the-eu

## Requirements

### req-build-and-maintain-payment-apis-in-go — met

- **Importance:** must_have
- **Confidence:** high
- **Reasoning:** Responsibility acme-2020-r01 shows payment APIs built in Go.
- **Matched nodes:**
  - `acme-2020-r01` (responsibility): "Built payment APIs in Go and cut latency by 30%."
- **Gaps:** none

### req-experience-with-terraform-for-infrastructure-as-code — not_met

- **Importance:** must_have
- **Confidence:** high
- **Reasoning:** No Terraform evidence in the KB.
- **Matched nodes:** none
- **Gaps:** No Terraform experience in the KB.

### req-must-be-authorized-to-work-in-the-eu — unknown

- **Importance:** must_have
- **Confidence:** low
- **Reasoning:** Work authorization is not recorded in the KB.
- **Matched nodes:** none
- **Gaps:** none

### req-deploy-services-on-kubernetes-with-go — partially_met

- **Importance:** nice_to_have
- **Confidence:** medium
- **Reasoning:** Go is present but there is no Kubernetes evidence.
- **Matched nodes:**
  - `technology-go` (technology): "Built payment APIs in Go and cut latency by 30%."
- **Gaps:** No Kubernetes experience.

### req-own-postgresql-schema-migrations-with-zero-downtime — met

- **Importance:** nice_to_have
- **Confidence:** high
- **Reasoning:** Responsibility acme-2020-r02 matches schema migrations.
- **Matched nodes:**
  - `acme-2020-r02` (responsibility): "Owned PostgreSQL schema migrations with zero downtime."
- **Gaps:** none

### req-lead-mobile-onboarding-in-kotlin-for-100k-users — met

- **Importance:** nice_to_have
- **Confidence:** high
- **Reasoning:** Responsibility globex-2022-r01 matches mobile onboarding.
- **Matched nodes:**
  - `globex-2022-r01` (responsibility): "Led mobile onboarding in Kotlin for 100K+ users."
- **Gaps:** none

### req-hold-an-aws-certification — met

- **Importance:** nice_to_have
- **Confidence:** high
- **Reasoning:** Certification-1 is an AWS certification.
- **Matched nodes:**
  - `certification-1` (certification): "AWS Certified Developer - Amazon (2021)"
- **Gaps:** none

## Contributions

| Requirement | Weight | Coverage | Contribution |
| --- | ---: | ---: | ---: |
| req-build-and-maintain-payment-apis-in-go | 3.0 | 1.0 | 3.0 |
| req-experience-with-terraform-for-infrastructure-as-code | 3.0 | 0.0 | 0.0 |
| req-must-be-authorized-to-work-in-the-eu | 3.0 | n/a | n/a |
| req-deploy-services-on-kubernetes-with-go | 1.0 | 0.5 | 0.5 |
| req-own-postgresql-schema-migrations-with-zero-downtime | 1.0 | 1.0 | 1.0 |
| req-lead-mobile-onboarding-in-kotlin-for-100k-users | 1.0 | 1.0 | 1.0 |
| req-hold-an-aws-certification | 1.0 | 1.0 | 1.0 |
