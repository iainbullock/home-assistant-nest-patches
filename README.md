# Home Assistant Nest camera patches

An independent, versioned patch collection and portable Docker Compose deployment
for Home Assistant Container **2026.11.2**. It is not an official HA release or a
Marketplace/HACS integration. Other HA versions require source review and tests.

## Why these patches exist

- Nest RTSP/HLS session reuse and retirement: replace failed/idle sessions, avoid
  unnecessary StopRtspStream calls for healthy idle sessions, and bound cleanup.
- Stop retired local workers during Nest unload before invalidating their Google
  token, including preload and pending fast-restart handling. This uses private
  HA Stream internals and must be reviewed on every HA update.
- Recorder tolerance for packets with backwards decode timestamps. This can drop
  packets; it trades occasional media glitches for a completed recording.
- Bounded transient Nest event-photo retries, retaining the 12-second total
  budget, and optional per-camera/event image-width overrides.
- A private, rotating operational audit of selected capture/recovery/attachment
  messages, with no raw messages, cloud URLs, Google event IDs or tokens.

These changes arose from field investigation of legacy Nest cameras. They are
workarounds, not a guarantee of recording availability or fixes for all models.
Smaller motion/person images helped one affected camera's HTTP500 download path;
that observation is not proof of a universal Google service limitation.

## Portable Compose project

`compose.yaml` contains the entire HA service; no Portainer-generated files are
needed. It preserves an external configuration volume and uses explicit media
and backup bind mounts. The project/container names default to `hass` and
`homeassistant`, matching the guarded migration path. Privileged host networking
matches that existing installation; review those privileges for another setup.

1. Copy this checkout to a stable directory on the Docker host, such as
   `/opt/homeassistant`. Git is optional on the target; a verified archive works.
2. Copy `.env.example` to `.env`, set the **existing** configuration-volume name,
   existing media/backup directories, timezone and optional width overrides.
   The directories and volume must already exist. Never commit local `.env`.
3. Back up the current deployment and configuration. Do not start a second HA
   instance using the same configuration volume.
4. With the current instance running, use `sh scripts/deploy.sh --check`.
   This compares the existing container with the rendered Compose configuration
   and checks the supported image digest, checksums and recorder completion.
5. When ready, run `sh scripts/deploy.sh`. It adopts the existing Compose project,
   preserves data mounts and recreates HA only if needed. It never pulls an image,
   updates HA, prunes Docker data or restarts unrelated services.
6. Check HA startup, enabled recorder automations and a real completed clip.

This guard currently targets an existing `hass`/`hass` service deployment with the
same mount targets. It intentionally refuses arbitrary installations. The user
must review/adapt it for other naming/topology; it is not a generic installer.

Portainer, Arcane or the Docker CLI may use the same Compose definition. A manager
must have the checkout/patch files and private environment on the Docker host,
resolve relative bind mounts consistently, and retain the existing project name.
Do not let two managers independently edit competing definitions for this project.
Import/adoption depends on the manager; no Arcane integration is installed here.

### Optional event-photo widths

Default width remains1600. Set the private environment variable to JSON, e.g.:

```dotenv
NEST_EVENT_IMAGE_WIDTH_OVERRIDES='{"0123456789":{"motion":480,"person":480}}'
```

The key is the first10hex characters of SHA256 of the SDK's device identifier.
The example is fictitious. Obtain the identifier/tag privately; do not enable
raw credential-bearing debug logs. Overrides support motion/person/sound and
integer widths160–1600. Settings alter only the event JPEG download request,
not camera video quality or recording duration. No camera-specific tags are
embedded in this public source.

## Logging and local automations

`/config/cctv_diagnostics/events.jsonl` retains safe-field records in up to16
files of2MiB each. This is size-based retention, not a guaranteed number of days.
Detailed temporary image-stage telemetry has been removed. Audit write failure
must not interrupt a capture; review log freshness separately.

Recording/notification/gallery automations are installation-specific and are
not included. This repository supplies patched modules and deployment tooling,
not an end-to-end security camera product. Existing automations continue to work.

## Rollback and upgrades

The deploy script privately saves rendered desired/current metadata under
`.deploy-state` (ignored by Git). Keep a **complete previous Compose definition**
and previous patch release until validation succeeds. A rendered Compose JSON
file with absolute binds can be used with `docker compose -p hass -f FILE up -d
--no-deps --no-build --pull never hass`. Inspect it first; do not restore an entire
HA backup to undo only a patch/deployment-path change.

Do not change the HA image tag alone: patch paths and private APIs are version
specific. Rebase against the new Core and SDK sources, run meaningful tests,
update digest/checksums, retain rollback, and test real recording/unload behavior.
`SHA256SUMS` checks integrity, not publisher authenticity; install trusted releases.

## Upstream contribution plan

Keep changes separate for review: Nest unload cleanup/session lifecycle and the
recorder guard belong in Home Assistant Core; image retries/configurability in
python-google-nest-sdm. Check current upstream first. Further reproduction and
upstream-quality regression tests are needed before proposing those changes.
No upstream issue or pull request has been submitted by this project.

## Tests and license

Run `python -m unittest discover -s tests -v` and `sha256sum -c SHA256SUMS`.
CI also parses/compiles the shipped Python files. Tests currently cover portable
width configuration and deployment guards; isolated image-import and live
recording checks must accompany a release. These are not the upstream HA suite.

Modified upstream sources are Apache-2.0; see LICENSE and NOTICE. The patch bundle
tracks the modules shipped by the pinned HA image. Deployment metadata, automation
backups, tokens, actual event media and private logs are deliberately excluded.

Optional TSDProxy labels preserve existing HTTPS discovery when enabled in private .env. They are ordinary Docker labels, not a dependency on Portainer or a requirement to run TSDProxy. The existing healthcheck and bounded Docker log rotation are included.
