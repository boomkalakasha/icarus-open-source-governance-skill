![BOOMKALAKASHA watermark](assets/brand/boomkalakasha/watermark-auto.svg)

# Icarus Open-source Governance

For enterprise/customer-derived, unknown-origin, or high-risk dual-use material,
read [enterprise legal risk](references/enterprise-legal-risk.md) and apply the
[final public-safety stage](references/final-public-safety.md) before any related
public exposure. Diagnostic PASS, a permissive license, and a disclaimer are not
publication permission. The signed gate requires `scripts/requirements-final-gate.txt`;
the existing core diagnostic checks remain standard-library based.

[简体中文](README.zh-CN.md) · [Skill](SKILL.md) · [Configuration](.icarus-open-source.example.yml) · [Audit Action](actions/audit-target/README.md) · [Evidence gates](references/evidence-gates.md)

> **先把风险说清楚，再把项目公开。**
>
> **Make the risks visible before making the project public.**

Before publishing an internal prototype, use this Skill to scan reachable history, make privacy and provenance risks explicit, align bilingual documentation, and assemble release evidence for a human-reviewed decision.

Turn privacy, provenance, documentation, licensing, and release evidence into one executable, reviewable path from internal repository to public open-source candidate.

<!-- icarus-release-fact: dynamic -->
Public packages and status are available from the
[latest GitHub Release](https://github.com/boomkalakasha/icarus-open-source-governance-skill/releases/latest)
and the [complete release history](https://github.com/boomkalakasha/icarus-open-source-governance-skill/releases).
An untagged source tree remains a candidate until its review, tag, CI, assets,
and Release evidence are complete.

The core audit uses Python's standard library and PowerShell; no project-specific package installation is required for the first contract and history review. Mature-tool checks are configured separately: this project never downloads Gitleaks or REUSE, never accepts a policy-supplied command, and reports their absence honestly.

## At a glance

| If you need to... | This Skill helps you... | The decision it supports |
| --- | --- | --- |
| Decide whether a repository is safe to publish | Validate the project contract, privacy, license, brand and release inputs | Separate a reviewable candidate from an unsafe “ready” claim |
| Understand what history exposes | Scan reachable commits, metadata, generated files and package contents | Turn hidden provenance or privacy surprises into findings to investigate |
| Reuse mature security and license checks safely | Call fixed Gitleaks and REUSE adapters when the target policy requires them | A redacted `PASS` / `HOLD` / `HUMAN_REVIEW` evidence row instead of a homemade scanner claim |
| Make public documentation feel intentional | Keep Chinese and English navigation aligned and make branding optional | Publish docs that are readable without making personal defaults look mandatory |
| Assemble a release that others can inspect | Build an evidence bundle with package, manifest, checksums and CI/security gates | Give a human reviewer concrete release evidence, not a green command alone |

Common uses include preparing an internal prototype for GitHub, checking a
repository before handing it to a client or community, or teaching a team why
source, history, metadata and release assets need separate review. The Skill
organizes evidence; it does not make legal, ownership or production decisions.

## 60-second path

For a first review, follow this order:

1. Copy the example configuration and replace only facts you can support.
2. Run the target audit, which validates the contract and scans current files
   plus reachable history.
3. Read every finding and decide privacy, license, bilingual-doc and branding
   actions instead of treating a passing scan as approval.
4. Run evaluations and package the candidate; review `dist/manifest.json` and
   `SHA256SUMS.txt` before requesting a PR, tag or GitHub Release.

```powershell
Copy-Item .icarus-open-source.example.yml .icarus-open-source.yml
python scripts/audit_target.py --root . --policy .icarus-open-source.yml --history
python scripts/run_evals.py
pwsh -NoProfile -File scripts/package.ps1
```

These commands validate a local candidate. They do not create a repository, push a branch, publish a tag, change GitHub settings, or prove production readiness.

The example policy marks Gitleaks and REUSE as `required`. Supply those tools
in the local or CI runner before calling a release-ready audit; the audit does
not install them. A missing required tool is `HOLD`; an `optional` missing tool
is `HUMAN_REVIEW`; an absent `integrations` section remains compatible with
older policies and is reported as `NOT_CONFIGURED`, not as proof that those
external checks ran.

When a scan reports a finding, classify it before editing: current-tree findings
usually need a source change; reachable-history findings may require a removal,
history rewrite decision or an explicit exception; metadata findings need an
author/committer review. Re-run the relevant scan after the decision and keep
the human review record with the candidate.

## What you get

**Illustrative evidence summary — redacted sample, not a scan result for this
repository:**

| Evidence stream | Example finding | Gate |
| --- | --- | --- |
| Current tree | No configured private-host pattern found | `PASS` |
| Reachable history | One token-shaped value: `[REDACTED_SECRET]` | `P1 HOLD` pending provenance review |
| Bilingual docs | Navigation and release-fact markers aligned | `PASS` |
| Package | Manifest and SHA-256 generated from one staged tree | `LOCAL_PASS` |
| Public host | Tag, CI run, assets and repository settings | `NOT_OBSERVED` |

Example decision: **HOLD public release** until the history finding is resolved
or explicitly accepted by an authorized reviewer. A local green scan alone
never upgrades the public-host evidence.

## What it covers

- A small `.icarus-open-source.yml` contract for project, license decision, privacy, brand, Git, release, evidence gates, and optional mature-tool integrations.
- Current-tree, reachable-history, commit-metadata, package, and generated-artifact risk checks as separate evidence streams.
- Bilingual public documentation and community templates with truthful support, security, and release boundaries.
- Optional branding: the bundled BOOMKALAKASHA kit is an example profile, not a project default or ownership claim.
- GitHub Flow, Conventional Commits, immutable SemVer, checksums, CI, CodeQL, and a release workflow that still requires review and separate authorization.
- A reusable release-documentation gate that keeps README release facts dynamic and checks tag/source-version alignment before packaging.

## Companion projects

- [AI-first Vibe Coding Skill](https://github.com/boomkalakasha/ai-first-vibe-coding-skill) — use it when agents are implementing and reviewing the project before the open-source gate.
- [Icarus AI Spring Scaffold](https://github.com/boomkalakasha/icarus-ai-spring-scaffold) — use it when a new Java 17 service needs a safe, reviewable starting structure.

## What it deliberately does not promise

- It is not legal advice and cannot decide copyright, trademark, employment, privacy, or third-party license rights.
- It cannot prove a remote GitHub setting, CI result, release asset, or a production/cutover state from local files.
- It does not authorize destructive history rewrites, public publication, or any personal GitHub-profile mutation.

## Configure a project

Copy the example to the candidate repository and replace only facts you can
support. From a Governance tool checkout, point `--root` at that candidate;
the policy path is resolved inside the target:

```powershell
Copy-Item .icarus-open-source.example.yml .icarus-open-source.yml
python scripts/audit_target.py --root . --policy .icarus-open-source.yml --history
```

`python scripts/validate.py` is intentionally different: it self-validates
this Governance package and does not audit an arbitrary target.

The optional `target` section customizes required files and bilingual README
paths. Policies created with 1.0.x remain valid without it and use the defaults
shown in `.icarus-open-source.example.yml`.

`integrations` accepts only `gitleaks` and `reuse`; each is `disabled`,
`optional`, or `required`. The policy never supplies executable paths, shell
snippets, or arbitrary arguments. `required` fails closed on a missing,
timed-out, or nonzero tool; `optional` preserves the same evidence but routes
the decision to `HUMAN_REVIEW`. A configured license decision is a maintainer
input, not legal approval; `review-required` therefore also produces
`HUMAN_REVIEW`.

`brand.mode` defaults to `none`. Use `subtle` or `full` only when the project owner intentionally chooses a replaceable brand profile. See [branding guidance](references/branding.md).

## Local evidence and package

`scripts/audit_target.py --root <repository> --policy .icarus-open-source.yml --history`
is the user-facing target audit. It validates target documents and reuses the
risk scanner for current files, reachable commits and author/committer metadata.
It reports locations and rules without echoing matched credential values. The
lower-level `scan_public_risks.py` remains available for focused scans.
Per-tool rows preserve `NOT_CONFIGURED`, `PASS`, `HOLD`, or `HUMAN_REVIEW` and
never echo a tool's raw output, matched secret, or temporary report path.

`scripts/package.ps1` stages the same source tree once, then creates `.skill`, `.zip`, `manifest.json`, and `SHA256SUMS.txt` under `dist/`. The manifest marks the source tree `clean` or `dirty`; only a clean exact-tag package is eligible for release review. Verify release assets again from the exact reviewed tag before publishing.

The release workflow refuses to reuse an existing release or draft for the
tag, creates one new draft, and verifies its complete expected asset set.
Publishing that draft remains a separate maintainer decision.

`VERSION` declares the local package version. GitHub Releases remain the source of truth for whether that version has been publicly published; an untagged candidate is not a public release.

## References and support

- [Public-readiness workflow](references/public-readiness.md)
- [Privacy and provenance](references/privacy-and-provenance.md)
- [Documentation and localization](references/documentation-and-localization.md)
- [GitHub delivery](references/github-delivery.md)
- [Release documentation synchronization](references/release-documentation-sync.md)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Support](SUPPORT.md) · [Changelog](CHANGELOG.md) · [License](LICENSE)

For GitHub behavior, use the official [community health](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file), [release](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases), and [CodeQL](https://docs.github.com/en/code-security/code-scanning/automatically-scanning-your-code-for-vulnerabilities-and-errors/about-code-scanning-with-codeql) documentation as the current source of truth.

## Final gate and local candidate 1.2.0

The final gate requires per-object content review, three independent approvals and a hash-pinned real Gitleaks run. Diagnostic or CI success never authorizes publication. Unreadable, encoding, size and binary gaps remain visible HOLD items. Release exports require a clean fixed Git commit; actual upload assets and archive members are checked against Git blobs. Preview packages cannot be released.

The protected release workflow installs one checksum-pinned scanner version; local diagnostics do not install tools. Owners must configure independent trust, environment approval, release permissions and a private preflight before the first public push. This local candidate has not changed remote settings. See [final public safety](references/final-public-safety.md).

通用方法提炼、既有所有者复用和原仓更名核验见[方法抽取参考](references/reusable-method-extraction.md)。该参考不替代企业来源审查、最终签名门禁或实际公开授权。
