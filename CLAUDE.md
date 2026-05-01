# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A collection of JSON Schemas (draft 2020-12) used by FedRAMP for marketplace listings, 20x authorization submissions, and Rev5 control documentation. There is no build system, runtime, or test suite — the artifacts are the schema files themselves.

## Validating schemas

Validate a schema file is well-formed JSON Schema using `ajv` (install once with `npm install -g ajv-cli`):

```bash
ajv validate -s <schema-file>.json -d <data-file>.json
```

To check the schema itself compiles without errors:

```bash
ajv compile -s <schema-file>.json
```

## Schema overview

| File | Purpose |
|------|---------|
| `20xSubmissionSchema.json` | CSP submission for FedRAMP 20x authorization — service ID, contacts, Key Security Indicators (KSIs) |
| `marketplace-cloud-service-offering.schema.json` | CSP's FedRAMP Marketplace listing — provider info, certified services, third-party dependencies, package access |
| `RV5.documentation.schema.json` | NIST SP 800-53 Rev5 control documentation — FedRAMP guidance and parameters per system class |

## Key conventions

### JSON Editor extensions (20x schema)
`20xSubmissionSchema.json` targets [JSON Editor](https://github.com/json-editor/json-editor) as the UI renderer. Non-standard fields used there:
- `"options": {"collapsed": true}` — collapse section by default
- `"format": "markdown"` — render as markdown editor (via the `markdownEditor` `$def`)
- `"format": "checkbox"` — render boolean as checkbox
- `"headerTemplate"` — template for array item headers
- `"options": {"input_width": "100%"}` — full-width input

These are UI hints, not part of the JSON Schema spec, and validators will ignore them.

### Rev5 naming convention
Keys in `RV5.documentation.schema.json` follow a strict pattern enforced by `patternProperties`:
- Control family container: `CTL-{2-letter-family}` (e.g. `CTL-AC`, `CTL-CA`)
- Individual control: `RV5-{family}-{family}{2-digit-number}` optionally followed by `({2-digit-sub})` (e.g. `RV5-CA-CA07`, `RV5-AC-AC02(01)`)
- `nist_ctrl_id` uses a different format: `{family}-{2-digit-number}` with optional ` ({2-digit-sub})` (e.g. `CA-07`, `AC-02 (01)`)

### System classes
FedRAMP 20x defines four system classes (`a`, `b`, `c`, `d`). In `RV5.documentation.schema.json`, controls either apply uniformly (`all_classes` + `required_for`) or differ per class (`varies_by_class`).

### FedRAMP IDs
`frid` in the marketplace schema is a unique FedRAMP-assigned identifier for a CSP. Assessor `id` must match `^\d{6}$`.
