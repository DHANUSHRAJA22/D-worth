---
name: Docker Compose Deployment
description: Build and verify D-worth's local Docker Compose development environment, container boundaries, health checks and runtime configuration.
---

# Workflow

1. Read `AGENTS.md`, system architecture, approved decisions and existing Docker/Compose files.
2. Assign container/Compose/runtime changes to `devops-engineer`; assign operator documentation/runbooks to documentation engineering.
3. Preserve local-only scope unless a deployment decision explicitly expands it. Do not add cloud, paid dependencies or public service exposure by default.
4. Keep secrets in local environment input, not committed files or image layers. Use least-privilege app credentials and separate migration owner access.
5. Preserve single-backend-process constraints where the in-process scheduler is enabled. Define health/readiness and graceful shutdown behavior.
6. Verify build, Compose configuration, service health, startup ordering and persistence using available Docker tooling. Avoid destructive volume cleanup without explicit approval.
7. Report exact commands/results, host prerequisites, exposed ports, data paths, assumptions and blocked checks.

# References

- [Docker Compose docs](https://docs.docker.com/compose/)
- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/)
- [D-worth system architecture](../../../docs/architecture/SYSTEM_ARCHITECTURE.md)
