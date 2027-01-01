---
name: PostgreSQL Backup Restore
description: Implement, verify and document D-worth local PostgreSQL backup retention and clean-database restore drills under D-020.
---

# Workflow

1. Read `AGENTS.md`, D-020 in `docs/decisions/TECHNICAL_DECISIONS.md`, database design and existing runbooks/scripts.
2. Assign backup scripts/operations changes to `devops-engineer`; assign restore runbook and outcome records to documentation engineering.
3. Follow the accepted policy: local logical custom-format backups, local target directory, 14-day retention, and a restore drill into a clean database. Do not quietly change schedule, retention, format or location.
4. Handle credentials using approved local environment/credential mechanisms. Never place credentials in command-line arguments, logs, project files or agent prompts.
5. Test backup creation, retention boundary, integrity/listing, restore into a disposable clean database, application migration compatibility and a basic data verification query.
6. Prove the drill used an isolated target and record source/target identifiers without disclosing secrets or sensitive financial records.
7. Report exact commands/results, tool versions, restore verification evidence, prerequisites, failure recovery and remaining gaps. Never label an unexecuted restore as verified.

# Safety

Do not drop or overwrite databases/volumes without explicit user approval and a uniquely identified disposable target. No database-owner credentials are exposed to agents or MCP servers.

# References

- [PostgreSQL `pg_dump`](https://www.postgresql.org/docs/current/app-pgdump.html)
- [PostgreSQL `pg_restore`](https://www.postgresql.org/docs/current/app-pgrestore.html)
- [D-worth decisions](../../../docs/decisions/TECHNICAL_DECISIONS.md)
