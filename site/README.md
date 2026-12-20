# Chart hosting

The site lives in `jupistar/nfl-team-report`. Cloudflare serves only `site/public/` at `charts.systemology.net`. The Worker needs no server code, external data, database bindings or application secrets.

## Release

The repository is public. Keep previews and datasets outside the published tree. Follow [the release instructions](../README.md#release-an-approved-preview) to prepare the approved edition and check the archive.

Review the changes under `site/`. Verify the new images against the approved preview and confirm that no archived media changed. Publish only from a reviewed commit. Push that commit to the `publish` branch of the same repository with a fast-forward update. Routine pushes to `main` do not deploy the Worker with the settings below.

## Workers Builds

Grant the Cloudflare Workers and Pages GitHub App access to `jupistar/nfl-team-report`. A public repository can appear in the picker and build once even when the app cannot receive pushes. If Cloudflare reports a disconnected repository, check the app’s selected repositories on GitHub.

| Setting | Value |
|---|---|
| Worker name | `nfl-charts` |
| Root directory | `/site/` |
| Production branch | `publish` |
| Preview builds | Off |
| Build command | Leave blank |
| Deploy command | `npx wrangler@4.160.0 deploy` |

For a new connection, confirm the hostname is free. Wrangler attaches the custom domain. Cloudflare may use the default branch on import. In that case, confirm `main` and `publish` point to the same approved commit before deploying. Then set the production branch to `publish` under Settings → Builds and check that preview builds are off.

Use a dedicated build token. Review its permissions after creation and remove unrelated grants. Limit Workers Routes edits to the `systemology.net` zone.

## Verify

Check the build result. Confirm that `/` redirects to `/qb/`, the newest cutoff appears first and an unknown week returns 404. Open the new cutoff page and an older one if available. Compare both new images with the approved files.

Each `/qb/YYYY/wNN/` keeps its own `anya.png` and `anya.gif`. The one-year immutable cache applies only to those images. Corrections require new URLs.

If a deployment fails, check the active version before retrying. To recover from a faulty release, restore the previous Worker version and reconcile the repository before the next release.
