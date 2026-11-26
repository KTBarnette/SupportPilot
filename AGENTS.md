# SupportPilot engineering instructions

1. Consult authoritative documentation and the locked SDK's public types for version-sensitive APIs. Use OpenAI Docs MCP when available and official OpenAI documentation otherwise. Record the source and version.
2. Never invent SDK methods, event schemas, model identifiers, pricing, or provider capabilities. Verify assumptions with narrowly scoped smoke tests.
3. Never expose, print, or commit credentials. Keep values out of logs, traces, screenshots, test artifacts, and browser bundles. Use placeholders in `.env.example`.
4. Use synthetic data exclusively. Keep proprietary code, real customer data, previous-employer materials, and real customer integrations out of the repository.
5. Keep changes isolated to SupportPilot. Require approval for global configuration changes, plugin installation, or work in other projects.
6. Add appropriate tests for new functionality and regressions. Use synthetic fixtures and deterministic adapters in default CI.
7. Record actual validation commands, results, and gaps against the tested commit. Label mocked, live, manual, and skipped checks.
8. Maintain traceability from each assessment requirement to implementation, acceptance criteria, test evidence, and the demonstration.
9. Update milestone status only when its acceptance criteria pass and the evidence is recorded.
10. Require explicit authorization before merging, deploying, provisioning paid infrastructure, modifying external services, changing repository visibility, publishing a Loom, or sending the submission email. Respect any specific authorization already granted.
11. Prefer a minimal, maintainable implementation with shared authorization, grounding, session state, and tool logic across chat and voice.
12. Surface blockers, assumptions, trade-offs, and incomplete validation in review notes and milestone updates.

Use one milestone branch at a time and preserve `main` as the stable baseline.
