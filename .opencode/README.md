# D-worth OpenCode tooling

This folder contains project-local OpenCode agents, skills, commands, and the lockfile-controlled Playwright MCP runtime. The MCP package is intentionally isolated from the frontend application dependencies.

## Requirements

- Node.js and npm available on `PATH` to the process running OpenCode. On Windows, invoke `npm.cmd` from PowerShell if the `npm` PowerShell shim is blocked by execution policy.
- The checked-in `.opencode/package.json` pins `@playwright/mcp` to an exact version. `.opencode/package-lock.json` records the full resolved dependency tree and registry integrity values.

## Clean installation

Run from the D-worth repository root:

```powershell
npm.cmd ci --prefix .opencode --ignore-scripts
npm.cmd ls --prefix .opencode --all
```

`npm ci` requires the committed lockfile and fails rather than rewriting it when the manifest and lock disagree. `--ignore-scripts` avoids running package lifecycle scripts; the Playwright MCP server is launched from its local installed CLI. Install the matching headless Chromium build once if it is not already present:

```powershell
node .opencode/node_modules/playwright/cli.js install chromium --no-shell
```

This installs the full Chromium build matching the Playwright version in the lockfile; it avoids system-wide Chrome and administrator-level browser components. The generated `node_modules` directory is ignored and must not be committed.

If npm is not on the current PATH but the approved portable Node installation is available, prepend its directory for this PowerShell process before running the commands, for example:

```powershell
$nodeBin = Join-Path $env:LOCALAPPDATA 'Tools\node-v26.15.1-win-x64'
$env:PATH = "$nodeBin;$env:PATH"
npm.cmd ci --prefix .opencode --ignore-scripts
```

OpenCode must also be started in an environment whose PATH can resolve `node`; the configured MCP command deliberately uses the local `node` executable rather than a dynamic package downloader. If Node was added to PATH while the shared OpenCode service was already running, start a fresh OpenCode process/service (or restart the service after saving active work) so the MCP child inherits the updated PATH.

## Updating Playwright MCP

1. Review the official Microsoft Playwright MCP release notes and the candidate package's dependency metadata. Do not use `latest` or an unreviewed range.
2. From the repository root, stage an exact version and regenerate the lockfile without installing or running lifecycle scripts (replace `X.Y.Z` only after review):

   ```powershell
   npm.cmd install --prefix .opencode --save-exact --package-lock-only --ignore-scripts '@playwright/mcp@X.Y.Z'
   ```

3. Review both `.opencode/package.json` and `.opencode/package-lock.json`. Confirm all resolved package entries have registry URLs and integrity digests; investigate unexpected registry hosts or dependency changes.
4. Install the reviewed tree cleanly and verify the installed tree:

   ```powershell
   npm.cmd ci --prefix .opencode --ignore-scripts
   npm.cmd ls --prefix .opencode --all
   ```

5. Keep `opencode.jsonc` pointing to `.opencode/node_modules/@playwright/mcp/cli.js`. Verify the local MCP startup and browser availability before considering the update complete. Do not replace the local path with `npx`, `latest`, or an unpinned global install.

The local Playwright MCP uses the lockfile-matched Chromium build (not a system-wide Chrome install), runs headless with an isolated in-memory context, and disables page-provided WebMCP tools. The configured `--allowed-hosts` value applies to MCP server host validation; it does **not** restrict browser navigation or redirects and is not an egress boundary. Agents must use only user-authorized URLs. If policy requires enforced loopback-only browser egress, add an OS/network proxy or firewall control; this project does not configure one. The MCP receives no unrestricted file-access flag, optional browser capabilities, persistent browser profile, or PostgreSQL connection. OpenCode permissions deny Playwright tools globally and opt in only the orchestrator, frontend engineer and QA engineer; local-file upload/drop and `browser_run_code_unsafe` tools are denied even for those agents.
