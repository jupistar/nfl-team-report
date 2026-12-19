# Chart hosting

The site lives in `jupistar/nfl-team-report`. Cloudflare serves only `site/public/` at `charts.systemology.net`. The Worker needs no server code, external data, database bindings or application secrets.

## Release

The repository is public. Keep previews and datasets outside the published tree. Follow [the release instructions](../README.md#release-an-approved-preview) to prepare the approved edition and check the archive.

Review the changes under `site/`. Verify the new images against the approved preview and confirm that no archived media changed. Publish only from a reviewed commit. Push that commit to the `publish` branch of the same repository with a fast-forward update. Routine pushes to `main` do not deploy the Worker with the settings below.

## Workers Builds

Create the `publish` branch from the first approved release. Connect the existing GitHub repository in Cloudflare Workers Builds and use these settings.

| Setting | Value |
|---|---|
| Worker name | `nfl-charts` |
| Root directory | `/site/` |
| Production branch | `publish` |
| Preview builds | Off |
| Build command | Leave blank |
| Deploy command | `npx wrangler@4.160.0 deploy` |

Confirm the hostname is available in the Systemology zone before the first deployment. The Wrangler configuration attaches the custom domain.

## Verify

Check the build result. Confirm that `/` redirects to `/qb/`, the newest cutoff appears first and an unknown week returns 404. Open the new cutoff page and an older one if available. Compare both new images with the approved files.

Each `/qb/YYYY/wNN/` keeps its own `anya.png` and `anya.gif`. The one-year immutable cache applies only to those images. Corrections require new URLs.

If a deployment fails, check the active version before retrying. To recover from a faulty release, restore the previous Worker version and reconcile the repository before the next release.
