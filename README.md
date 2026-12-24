<div align="center">
  <img src="https://cdn.jsdelivr.net/gh/elcoosp/vexillum@main/docs/logo.png" alt="Vexillum Logo" width="300"/>
  <p>
    <strong>Self-hosted badge server that renders 544 designed variants to six image formats.</strong><br/>
    Vexillum compiles React + Tailwind badge templates to HTML once at build time, then substitutes slot markers and renders each request in Rust with <a href="https://github.com/kane50613/takumi">takumi</a> — no browser or headless Chromium. It serves static badges, live data from GitHub, npm, crates.io and Docker Hub, and arbitrary JSON, and ships as a single origin binary, a Cloudflare Worker for static SVG at the edge, and a React dashboard.
  </p>
  <p>
    <a href="https://github.com/elcoosp/vexillum/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/elcoosp/vexillum/ci.yml?style=flat-square&label=build" alt="Build status"/></a>
    <a href="Cargo.toml"><img src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue?style=flat-square" alt="License: MIT OR Apache-2.0"/></a>
    <a href="crates/templates/assets/registry.json"><img src="https://img.shields.io/badge/variants-544-a855f7?style=flat-square" alt="544 badge variants"/></a>
    <a href="crates/templates/assets/registry.json"><img src="https://img.shields.io/badge/formats-SVG%20%C2%B7%20PNG%20%C2%B7%20JPG%20%C2%B7%20WebP%20%C2%B7%20GIF%20%C2%B7%20APNG-blue?style=flat-square" alt="Six output formats: SVG, PNG, JPG, WebP, GIF, APNG"/></a>
  </p>
  <p>
    <a href="#quickstart">Quickstart</a> •
    <a href="#features">Features</a> •
    <a href="#how-it-works">How it works</a> •
    <a href="#usage">Usage</a> •
    <a href="#status">Status</a>
  </p>
</div>

## Quickstart

Requires Rust stable (edition 2024), Node.js 24, and pnpm 12.15.

```bash
# 1. generate the icon catalogs (gitignored build inputs)
cargo run -p vexillum-icon-assets --bin dump-brand-index
python3 scripts/gen-icondata-catalog.py

# 2. install workspace dependencies and compile the 544 badge templates
pnpm install --frozen-lockfile --allow-build=esbuild --allow-build=@parcel/watcher
pnpm --filter @vexillum/compiler compile

# 3. start the origin server
cargo run -p vexillum-server -- --listen 127.0.0.1:8080 --data-dir ./data
```

In a second terminal, request a badge:

```bash
curl -sS 'http://127.0.0.1:8080/badge/foundational/c01-01/build/passing?format=svg' -o badge.svg
```

```text
HTTP/1.1 200 OK
content-type: image/svg+xml
cache-control: public, max-age=3600, immutable
x-variant: c01-01
x-tier: free
content-length: 12488
```

## Features

- **544 variants across 34 collections**: every variant is a distinct CSS-rendered design, not just a color swap. `GET /v1/variants` returns the full manifest and `badge-collections.html` is the design source.
- **Six output formats in one Rust pipeline**: SVG, PNG, JPG, WebP, GIF, and APNG at 1x, 2x, or 3x scale. Animated formats sample the CSS keyframe timeline; static renders freeze animations.
- **Live badges with a SSRF guard**: GitHub stars, forks, issues, releases, and workflow status; npm, crates.io, and Docker Hub stats; arbitrary JSON via JSONPath subset; a Shields-compatible endpoint schema. Every user-supplied URL is resolved and dialed only to globally routable addresses.
- **Contrast-guarded theming**: OKLCH semantic tokens with named presets, hex seeds (`?seed=`, `?seed2=`), and dark mode. Every foreground/background pair is test-enforced at WCAG AA (4.5:1) or better — the engine nudges the background instead of returning unreadable text.
- **Icon catalog in every variant**: 3,467 Simple Icons brands and 33,987 icondata glyphs across 19 sets, selected with `?icon=`, plus sanitized SVG uploads.
- **Two-tier cache and structural keys**: moka in memory plus redb on disk, keyed by a SHA-256 of the render inputs, with ETag revalidation and gzip for compressible formats.
- **Optional API keys**: anonymous rendering works from any README; keys add higher rate limits, WebP/GIF/APNG output, icon uploads, and per-key origin pinning.

## How it works

The authoring side lives in TypeScript, the serving side in Rust. `@vexillum/badges` holds the generated TSX components; `@vexillum/compiler` runs React SSR plus the Tailwind CLI and emits HTML the Rust side embeds. At request time `crates/render` substitutes the slot markers, resolves the theme and icon, and calls `takumi::from_html` to produce the image.

```mermaid
flowchart LR
  A["packages/badges<br/>TSX components"] -->|React SSR + Tailwind| B["packages/compiler<br/>out/*.html"]
  B --> C["crates/templates<br/>embedded HTML + CSS"]
  D["GET /badge/…"] --> E["crates/api<br/>routing · auth · cache"]
  E --> F["crates/render<br/>substitute · measure"]
  C --> F
  F --> G["takumi::from_html"]
  G --> H["SVG · PNG · JPG · WebP · GIF · APNG"]
```

Workspace layout:

| Path | What it contains |
| --- | --- |
| `apps/api` | `vexillum-server` origin binary (axum) |
| `apps/worker` | Cloudflare Worker (static SVG at the edge, wasm32) |
| `apps/web` | Vite + React dashboard and badge playground |
| `packages/badges` | 544 generated TSX components, slots, themes, registry |
| `packages/compiler` | React SSR to HTML + Tailwind + Rust asset emitter |
| `packages/converter` | HTML + CSS to TSX/registry converter |
| `packages/sdk` · `packages/themes` | Typed API client and JS theme mirror |
| `crates/render` · `crates/templates` | Render pipeline and embedded templates |
| `crates/api` · `crates/auth` · `crates/cache` | Routes, keys and tiers, two-tier cache |
| `crates/data` · `crates/icons` · `crates/theme` | Live data services, icon catalog, color engine |

## Usage

### Static badges

```bash
# full id, PNG at 2x with the rose preset
curl -sS 'http://localhost:8080/badge/foundational/c01-01/build/passing?format=png&scale=2&theme=rose' -o badge.png

# index form: /badge/foundational/01/... resolves to c01-01
curl -sS 'http://localhost:8080/badge/foundational/01/build/passing'

# seeded brand color and dark background
curl -sS 'http://localhost:8080/badge/foundational/c01-01/build/passing?seed=ec4899&mode=dark'
```

### Live badges

```bash
curl -sS 'http://localhost:8080/badge/github/stars/owner/repo'
curl -sS 'http://localhost:8080/badge/github/actions/status/owner/repo/ci.yml'
curl -sS 'http://localhost:8080/badge/npm/v/react'
curl -sS 'http://localhost:8080/badge/crates/v/serde'
curl -sS 'http://localhost:8080/badge/docker/pulls/library/nginx'
curl -sS 'http://localhost:8080/badge/dynamic/json?url=https://example.com/data.json&query=stats.count&label=total'
```

### Query parameters

| Parameter | Values |
| --- | --- |
| `format` | `svg` (default), `png`, `jpg`, `webp`, `gif`, `apng` |
| `scale` | `1`, `2`, `3` |
| `theme` | `slate`, `blue`, `violet`, `pink`, `red`, `amber`, `green`, `teal`, `brand:<hex>` (`rose` and `emerald` alias `pink` and `green`) |
| `seed` · `seed2` | hex color seed for the whole palette / the value segment |
| `mode` | `light` · `dark` |
| `icon` | `simple:<slug>`, `icondata:<slug>`, `upload:<hash>`, bare slugs, `none` |
| `icon.color` · `icon.size` | `auto` (currentColor), `brand`, any CSS color / pixel size |
| `extra` · `extra2` | third and fourth segments on tri- and quad-segment variants |
| `font` | bundled slug (`inter`, `jetbrains-mono`, `instrument-serif`, `space-mono`) or a Google Fonts slug |
| `pad` | explicit padding in pixels (static output auto-trims by default) |
| `key` | optional `vx_live_*` / `vx_test_*` API key |

Errors are RFC 7807 `application/problem+json` with a stable `type` per error class.

### HTTP API

| Route | Purpose |
| --- | --- |
| `GET /badge/:collection/:variant/:label/:value` | static badge |
| `GET /badge/:service/*path` | live data badge (github, npm, crates, docker) |
| `GET /badge/dynamic/json` · `GET /badge/endpoint` | arbitrary JSON and Shields endpoint schema |
| `GET /v1/variants` · `GET /v1/meta` | registry manifest and URL grammar |
| `GET /v1/themes` · `POST /v1/themes` | presets / guardrail-corrected brand theme |
| `GET /v1/icons` · `POST /v1/icons` | icon catalog / sanitized SVG upload |
| `GET /v1/fonts` · `GET /v1/stats/popular` | font catalog / popular badge ranking |
| `GET /health` · `GET /metrics` | liveness and Prometheus metrics |

## Status

> [!NOTE]
> Version 0.2.0. CI runs on every push: `cargo check -p vexillum-worker --target wasm32-unknown-unknown`, `cargo test --workspace` (283 tests), typechecks and tests across the TypeScript packages (253 tests in Chromium), template verification for all 544 variants, production builds, and a 544-image visual regression gate at 0.1% tolerance. Consider the API stable enough to self-host, but expect breaking changes while the version is below 1.0.

Deployment notes, environment variables, and the GitHub OAuth setup for the dashboard are in the [deploy runbook](docs/DEPLOY-RUNBOOK.md). Questions and bug reports go to [GitHub Issues](https://github.com/elcoosp/vexillum/issues).

## Learn more

- [Deploy runbook](docs/DEPLOY-RUNBOOK.md) — Docker, Fly.io, Caddy, OAuth app, secrets
- [Template compiler](packages/compiler/) — SSR, Tailwind, registry emission
- [Badge converter](packages/converter/) — HTML + CSS to TSX components
- [SDK](packages/sdk/) — typed client for the badge URL grammar
- [Dashboard and playground](apps/web/) — live editor and account management
