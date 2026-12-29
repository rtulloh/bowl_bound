# GitHub issue tracking

[GitHub Issues](https://github.com/rtulloh/bowl_bound/issues) is the source of truth
for bugs, improvements and planned work. Create or update an issue when a problem
is reported, including quick fixes. Search existing issues before creating duplicates.
Do not create repository-local ticket files or regenerate a local issue index.

[BowlBound planning project](https://github.com/users/rtulloh/projects/2) is the
release-planning and ticket-prioritization board. It is separate from Paydirt’s
Project 1. Issues remain the authoritative problem and acceptance record; project
fields organize scheduling and release views. Keep project priority consistent
with repository priority labels when both are used.

Each issue needs a clear problem, expected behavior, public-safe reproduction or
evidence, acceptance criteria, canonical roadmap milestone, and exactly one
priority label: `priority:high`, `priority:medium` or `priority:low`. High means
incorrect gameplay, data loss, unusable installation or another serious blocker;
Medium covers ordinary functionality and usability; Low covers minor polish and
exploratory improvements. Reassess priority when evidence or impact changes.

Record implementation commits, checks and remaining limitations in the issue.
A tested implementation awaiting owner play-test stays open and explicitly says
so; close only when applicable acceptance and play-test confirmation are complete.
Preserve prior evidence when scope or status changes. Repository labels carry
priority independently of optional GitHub Project fields.

Historical charts, PDFs, saves and detailed audits remain private: link only
public-safe summaries and synthetic examples. Do not upload private evidence to
GitHub issues or comments.

## Migration

GitHub Issues is now the only tracked backlog. Every repository-local ticket was
imported or linked to GitHub before the local ticket files were removed. Legacy
IDs such as DATA-069 remain in migrated titles for search; preserve prior
evidence, confirmation requirements and migrated legacy IDs when editing an
issue.

Local ticket files under `docs/dev-notes/issues`, their creation/index scripts
and dedicated tests are retired. `docs/dev-notes/issue-tracker.md` remains only as
a link redirect. Historical notes may quote retired commands or paths as
evidence; they are not current instructions. Do not recreate local tickets or a
generated index.

## Paydirt consultation

Reviewed Paydirt `AGENTS.md:390–409` (GitHub-canonical tracking with an offline
fallback) and the owner-run migration report schema. Adapted the explicit
repository, source identity and preserved-history mapping. Unlike Paydirt’s
fallback, Bowl Bound retires local ticket creation entirely at the owner’s
request. Do not copy game behavior or add a runtime dependency.

Cleanup is tracked in [GitHub #343](https://github.com/rtulloh/bowl_bound/issues/343),
milestone 48.
