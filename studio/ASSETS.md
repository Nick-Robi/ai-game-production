# Open & Free Asset Sourcing Guide (`asset_scraper` & `policy_analyst`)

> **Executive Summary:** Programmatic asset harvesting for commercial games must pair **sanctioned retrieval channels** (official REST APIs, Git repositories, npm packages, and bulk archives) with **machine-verified SPDX license filtering** and **cryptographic provenance logging**. Never run unauthorized HTML scrapers or bypass anti-bot/auth gates, and never treat user-tagged `"free"` or `"CC0"` uploads as clean without verifying trademark, DRM, font-naming, and ripped-IP constraints.

---

## 1. License Policy Matrix for Modification & Commercial Shipping

| Tier | SPDX / License IDs | Modify & Ship in Closed-Source Commercial Game? | Raw / Open-Source Repo Redistribution? | Studio Gate & Obligations |
|---|---|---|---|---|
| **Tier 0 — First-Party Studio / Licensed AI** | `LicenseRef-Studio-Original`, `LicenseRef-Studio-AI-Generated` | **Yes** (subject to `PRODUCTION.md` Autonomy Mode & clean-model gate) | Studio-controlled | First-party assets under `game/assets/original/` or registered via `ingest-local --ai-generated --generator-model <model>`. **Mainlined Option 1 (`$0` + Google AI Ultra):** `gemini-nano-banana-2.1` (paid Gemini API/Ultra credits), `FLUX.2-klein-4B` / `Qwen-Image-Edit-2511` / `IC-Light v1` / `MV-Adapter` (Apache-2.0), `pixal3d.cpp` (`TRELLIS.2-4B` + `Pixal3D`, MIT, `--webp off`, local RTX 5080 or `colab` CLI Linux GPU burst; note Meta `DINOv3 §1(b)(v)` bars firearms/military assets), `BiRefNet` / `xatlas` / `Material Maker CLI` / `MatFuse` / `SkinTokens` / `UniRig` (MIT), `Kimodo (SOMA)`. **Option 3 ON-HOLD (M0 Paid Opt-In):** `Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6` TokenHub (owner M0 budget + browser ToS check required). Hard-block non-commercial/geo-restricted/litigated generators (`FLUX.1 Kontext [dev]`, `FLUX.1 [dev]`, `FLUX.2 [klein] 9B`, `FLUX.2 [dev]`, `Qwen-Image 2.1`, `IC-Light v2`, `BRIA RMBG 2.0`, `nvdiffrast`, `PartField`, `PartUV`, `CHORD`, `HY-Motion 1.0`, `Kimodo SMPL-X`, `Hunyuan3D-2.x`, `F5-TTS`, `Fish Speech`, `MMAudio`, `Suno`, `Udio`); log `license_snapshot_sha256`, visual provenance shards, `human_authorship_ledger.json`, Steam Jan 2026 AI & EU AI Act Art. 50 (`C2PA`) disclosures. |
| **Tier 1 — Green (Zero-Attribution)** | `CC0-1.0`, US Federal Public Domain (`17 U.S.C. § 105`) | **Yes** (unrestricted editing, kitbashing, baking, resynthesis) | **Yes** | Log source URL + `SHA-256` + timestamp; strip third-party trademarks/government insignia (e.g., NASA logos under `14 CFR Part 1221`). |
| **Tier 2 — Green (Permissive Notice)** | `MIT`, `ISC`, `BSD-2-Clause`, `BSD-3-Clause`, `Apache-2.0`, `OGA-BY-3.0`, `OFL-1.1-no-RFN` | **Yes** | **Yes** (keep license/copyright file; OFL fonts cannot be sold standalone) | Auto-append copyright notice + license text (plus `NOTICE` for `Apache-2.0`) to `game/THIRD_PARTY_NOTICES.txt` and in-game Legal screen. |
| **Tier 3 — Green (Compiled-Game EULA & Vetted Anime Terms)** | `LicenseRef-Sonniss-GDC-RoyaltyFree`, `LicenseRef-Fab-Standard` (Epic Fab / Megascans), `LicenseRef-VRoid-Studio-Preset`, `LicenseRef-VRM-1.0-Commercial`, `LicenseRef-VRM-0.x-Commercial`, `LicenseRef-VN3-Commercial`, `LicenseRef-UCL-2.0`, `LicenseRef-UCL-3.0` | **Yes** (**compiled/packaged** inside playable game builds only; zero royalties; subject to verified VRM `meta` / `--license-terms` JSON) | **STRICTLY FORBIDDEN** (no raw/modified standalone files in public repos or packs; **no AI/ML training**; **VRoid Studio presets may NOT power a character-creator service**) | Keep raw sources in private LFS/storage only; compile into engine archives (`.pak`, `.pck`, `.bank`, `.bnk`). For `.vrm`, `scripts/asset_pipeline.py` parses embedded VRM `0.x`/`1.0` `meta` (`commercialUsage`, `modification`, `redistribution`, violent/sexual/political flags) fail-closed; for `VN3`, `UCL 2.0/3.0`, and `VRoid-Studio-Preset`, pass `--license-terms <sheet.json>` asserting commercial game permission, individual vs corporate scope, credit/logo rules, and `is_character_creator_service=false`. |
| **Tier 4 — Yellow (Conditional Cure)** | `CC-BY-3.0`, `CC-BY-4.0`, `OFL-1.1-RFN` | **Conditional** (requires specific technical/legal cures) | **Conditional** | **`CC-BY`**: Auto-credit author + link + `"modified"` note; **flag for `policy_analyst` on consoles** (`CC-BY-4.0` §2(a)(5)(B) bans Effective Technological Measures/DRM unless dual-licensed `OGA-BY-3.0` or covered by a creator TPM waiver). **`OFL-1.1-RFN`**: Rename OpenType `name` IDs `1, 3, 4, 6, 16, 21` whenever subsetting/editing. |
| **Tier 5 — Red-List (Hard Block)** | `CC-BY-NC*`, `CC-BY-ND*`, `CC-BY-SA*`, `GPL-2.0*`, `GPL-3.0*`, `AGPL-3.0*`, `CC-Sampling-Plus-1.0`, `LicenseRef-BBC-RemArc`, `Ubuntu-font-1.0`, `LicenseRef-HoYoverse-Fan-NC`, Ripped / Datamined / Official Fan MMD (`.pmx`/`.pmd`), Unlicensed / Headerless | **NO — QUARANTINE / REJECT** | **NO** | `NC` bans commercial games; `ND` bans modification; `SA`/`GPL` trigger viral copyleft on adapted art/shaders; `Sampling+` bans game trailers/ads; `RemArc` (BBC SFX) is strictly non-commercial. **Hard-block ripped/datamined game assets AND official-but-non-commercial fan releases** (e.g., HoYoverse/miHoYo — *Genshin Impact*, *Honkai: Star Rail*, *Honkai Impact 3rd*, *Zenless Zone Zero* — Aplaybox official MMD/PMX packs, non-commercial `.pmx`/`.pmd` archives, `"ripped"`/`"datamined"` uploads, and AI LoRAs trained on those IPs). **Style is not copyrightable**—build legal anime looks via original characters + MIT cel/toon shaders (`MToon`, `lilToon`, `godot-vrm`). |

---

## 2. Verified Programmatic & Bulk Asset Sources

### A. 3D Models, Rigged Characters, Modular Kits, PBR Materials & HDRIs

| Source | Verified API / Git / Bulk Channel | SPDX / Terms | Auth, Rate Limits & Mandatory Ingestion Rules |
|---|---|---|---|
| **[Patch Public Asset Library](https://patch.gg/create/toolbox/assets)** | Keyless REST API: `https://patch.gg/api/v1/assets/search`, `/facets`, `/assets/{id}` (via `scripts/asset_pipeline.py search --provider patch`) | `CC0-1.0` (`~74%`) & `CC-BY-4.0` (`~26%`) | **Zero-auth, `$0` mega-aggregator** (~59k ready `.glb`/PBR/HDRI/sprite/audio/shader assets from Kenney, Poly Haven, ambientCG, KayKit, SimReady, ABO, Incompetech, OpenGameArt) with polygon/texture/collision/`ai=false` filters and verified `SHA-256` downloads. **Asset Library ONLY:** never copy community game/block repos governed by the default **`Patch-License`** off Patch (Tier 5 blocked). |
| **[Poly Haven](https://polyhaven.com)** | REST API: `https://api.polyhaven.com` (`/types`, `/categories/{type}`, `/assets`, `/info/{id}`, `/files/{id}`) · [OpenAPI Spec](https://api.polyhaven.com/api-docs/swagger.json) | `CC0-1.0` | **Mandatory custom `User-Agent`** (`StudioPipeline/1.0 (contact@domain)`); default `python-requests`/`curl` returns `HTTP 403`. Verify MD5 hashes from `/files/{id}`; live-API UI tools should display *"Powered by Poly Haven"*. |
| **[ambientCG](https://ambientcg.com)** | REST API v3 (`https://ambientcg.com/api/v3/...`) & legacy v2 (`https://ambientcg.com/api/v2/full_json?type=Material,3DModel,HDRI,Decal&limit=250`) · [Docs](https://docs.ambientcg.com/) | `CC0-1.0` | Keyless public `GET`; throttle/cache locally and never scrape HTML. Note: `.sbsar` files are `CC0-1.0` but require offline baking to PNG/KTX2 or Adobe's Substance Engine runtime. |
| **[Kenney](https://kenney.nl)** | Starter Git repos: `https://github.com/KenneyNL` · Bulk offline archive: [Kenney Game Assets All-in-1](https://kenney.itch.io/kenney-game-assets) via `butler` | `CC0-1.0` | First-party clean `CC0-1.0` `.glb`/`.fbx`/2D/UI/audio. No public REST search API on `kenney.nl`—use Git repos or the All-in-1 bundle rather than HTML scraping. |
| **[Quaternius](https://quaternius.com)** | Direct `.zip` packs or paid *All-in-One* bulk archive (itch.io / Patreon) | `CC0-1.0` | Clean first-party low-poly modular kits and rigged humanoid/creature `.glb`/`.fbx` packs. Avoid scraping Google Drive/HTML links. |
| **[KayKit (Kay Lousberg)](https://kaylousberg.itch.io)** | Authenticated `itch.io` API / `butler` on claimed/owned packs | `CC0-1.0` (free packs) | Free public packs are `CC0-1.0`; inspect bundled `LICENSE.txt` on paid *Extra*/*Complete* tiers before any raw open-source redistribution. |
| **[Smithsonian Open Access 3D](https://3d.si.edu)** | REST API: `https://api.si.edu/openaccess/api/v1.0/search` (`online_media_type:3d`) · AWS S3 / Git: [`github.com/Smithsonian/OpenAccess`](https://github.com/Smithsonian/OpenAccess) | `CC0-1.0` (**filtered subset only!**) | **Strictly assert `usage.access == "CC0"`**! Non-CC0 scans on `3d.si.edu` are non-commercial only under Smithsonian ToS. Strip Smithsonian logos/marks. |
| **[NASA 3D Resources](https://science.nasa.gov/3d-resources/)** | Official Git clone: `git clone https://github.com/nasa/NASA-3D-Resources.git` | `17 U.S.C. § 105` (US Gov PD) | **Mandatory texture edit:** Paint out NASA Meatball, Worm, and Seal insignia (`14 CFR Part 1221` bans commercial logo use) and check subfolder `README`s for JPL/Caltech contractor restrictions. |
| **[Poly Pizza](https://poly.pizza)** | REST API: `https://api.poly.pizza/v1.1` (`x-auth-token: <KEY>`, `<= 32` items/page) | Mixed (`~31% CC0-1.0`, `~69% CC-BY`) | Explicitly filter `License=CC0` when zero-attribution is required; auto-log creator attribution on `CC-BY` models. |
| **[Sketchfab API v3](https://docs.sketchfab.com/data-api/v3/index.html)** | `GET https://api.sketchfab.com/v3/search?type=models&downloadable=true&license=cc0` → `/v3/models/{uid}/download` | Per-model (`cc0`, `by` only) | Requires OAuth2 / API Token; honor `HTTP 429` + `Retry-After`; never scrape WebGL viewers. **Mandatory human ripped-IP review** before build inclusion. |
| **[Objaverse / -XL](https://objaverse.allenai.org/)** | Python SDK (`objaverse`) / Hugging Face (`allenai/objaverse`) | Wrapper: `ODC-By-1.0`; **Meshes: Mixed!** | **Never ingest unfiltered!** Filter strictly to `license == "cc0"`, exclude unlicensed GitHub/Thingiverse rows in `-XL`, and re-verify live Sketchfab UID status against DMCA takedowns. |
| **[VRoid Studio (pixiv)](https://vroid.com/en/studio)** | Official desktop export (`.vrm` 0.x / 1.0) ingested via `ingest-local --license LicenseRef-VRoid-Studio-Preset --license-terms <json>` | `LicenseRef-VRoid-Studio-Preset` | Commercial games allowed using VRoid outputs and standard presets (verify individual items for special clauses); **strictly forbidden** to build a character-creator service from VRoid base meshes. Exports ready humanoid rig, blendshapes/visemes, and spring bones. |
| **[100Avatars (Polygonal Mind)](https://www.polygonalmind.com/100avatars)** | Official bulk drops (`.vrm` / `.fbx`) indexed in `--provider curated` & ingested via `ingest-local` | `CC0-1.0` | Stylized rigged VRM/FBX avatar drops (`CC0-1.0`); clean zero-attribution humanoid bases with blendshapes/visemes ready for style re-texturing. |
| **[VRoid Hub / BOOTH (VRM / VN3)](https://hub.vroid.com)** | Per-model licensed download (`.vrm` / archive); **fail-closed `meta` + `--license-terms` audit** | Per-model (`CC0-1.0`, `CC-BY-4.0`, `LicenseRef-VRM-1.0-Commercial`, `LicenseRef-VN3-Commercial`) | **Never assume commercial rights!** `scripts/asset_pipeline.py` inspects embedded VRM `0.x`/`1.0` `meta` (`commercialUsage`, `personal_commercial_use` vs `corporate_commercial_use`, `modification`, `redistribution`, violent/sexual/political content flags) and requires an explicit `--license-terms` JSON sheet for BOOTH **VN3** modular licenses. |
| **[Unity-Chan (UCL 2.0 / 3.0)](https://unity-chan.com)** | Official package download via `ingest-local --license LicenseRef-UCL-3.0 --license-terms <json>` | `LicenseRef-UCL-2.0` / `LicenseRef-UCL-3.0` | Commercial games permitted with required UCL logo/credit and brand guidelines (verify specific package `LICENSE` file); standalone asset resale/redistribution forbidden. |
| **Anime Cel / Toon Shaders (`MToon`, `lilToon`, `godot-vrm`)** | Official Git repos: UniVRM **MToon** (`vrm-c/UniVRM`), **lilToon** (`lilxyzw/lilToon`), **`godot-vrm`** (`V-Sekai/godot-vrm`) | `MIT` (verify each repo's `LICENSE` file before vendoring) | Legal "Genshin-caliber" cel/toon rendering via original models + ramp textures, SDF face shadows, rim lighting, and VRM spring-bone/expression import—zero ripped assets or infringing IP. |

> **3D & Anime Red-List Warnings:**
> - Block **[Scan the World](https://www.myminifactory.com/scantheworld)** (`CC-BY-NC-SA-4.0`) and never automate against **[ShareTextures](https://www.sharetextures.com)** (ToS bot ban).
> - **Hard-Block HoYoverse / Ripped Game Models & Non-Commercial MMD (`.pmx`/`.pmd`)**: Datamined/ripped meshes from *Genshin Impact*, *Honkai: Star Rail*, *Honkai Impact 3rd*, or *Zenless Zone Zero* are copyright infringement; even HoYoverse's *official* Aplaybox MMD/PMX fan releases are strictly **non-commercial, no redistribution, no standalone games**, and character designs/names/logos are trademarked. `scripts/asset_pipeline.py` hard-blocks HoYoverse/miHoYo/Aplaybox/ripped/datamined markers, non-commercial `.pmx`/`.pmd` packs, and AI LoRAs referencing those IPs (`policy_analyst` escalation required only if a formal direct IP licensing agreement exists). **Art *style* is not copyrightable**—achieve anime quality legally via original silhouettes + VRoid/CC0/AI-original bases + `MToon`/`lilToon`/`godot-vrm` shading.

---

### B. 2D Sprites, UI Vector Icons, Color Palettes, Typography & Shaders

| Source | Verified API / Git / Package Channel | SPDX / Terms | Auth, Rate Limits & Mandatory Ingestion Rules |
|---|---|---|---|
| **[OpenGameArt](https://opengameart.org)** | Advanced filter URL: `https://opengameart.org/art-search-advanced?field_art_type_tid[]=9&field_art_licenses_tid[]=4` (`tid=4` = `CC0`) | Mixed (`CC0-1.0`, `OGA-BY-3.0`, `CC-BY*`, `GPL*`) | No REST API; honor `robots.txt` (`Crawl-delay: 10`). Allow `CC0-1.0` (`tid=4`) and `OGA-BY-3.0` (console-DRM safe with credit); quarantine `GPL-*`/`CC-BY-SA-*`; inspect multi-license node notices. |
| **[Lucide Icons](https://lucide.dev/license)** | `git clone https://github.com/lucide-icons/lucide.git` · `npm i lucide-static` | `ISC` + Feather `MIT` | Commercial-safe UI SVGs; preserve both `ISC` and upstream Feather `MIT` copyright notices in `THIRD_PARTY_NOTICES.txt`. |
| **[Phosphor Icons](https://phosphoricons.com)** | `git clone https://github.com/phosphor-icons/core.git` · `npm i @phosphor-icons/core` | `MIT` | 6 consistent stroke/fill weights ideal for hover/focus/active HUD states; retain `MIT` notice. |
| **[Tabler Icons](https://tabler.io/icons)** | `git clone https://github.com/tabler/tabler-icons.git` · `npm i @tabler/icons` | `MIT` | 5,000+ outline/filled 24×24 SVGs; retain `MIT` notice. |
| **[Material Symbols](https://fonts.google.com/icons)** | `git clone https://github.com/google/material-design-icons.git` · `npm i @material-symbols/svg-400` | `Apache-2.0` | Variable font (`FILL`, `wght`, `GRAD`, `opsz`) + static SVGs; retain `Apache-2.0` license. |
| **[Game-icons.net](https://game-icons.net/about.html)** | `git clone https://github.com/game-icons/icons.git` (`icons/<author>/<icon>.svg`) | **`~95% CC-BY-3.0`** + small **`CC0-1.0`** list | **NOT blanket `CC0`!** Parse repo `license.txt` by `<author>` directory to auto-credit `CC-BY-3.0` authors (and check console DRM rules) or restrict to the enumerated `CC0` contributor folders. |
| **[Lospec Palettes](https://lospec.com/palette-list)** | `https://lospec.com/palette-list/<slug>.json` (`.hex`, `.gpl`) & `https://api.lospec.com` (Bearer token) | Unprotected color hex facts | Ingest hex arrays / `.gpl` swatches only; **never** scrape or bundle copyrighted artist preview pixel art. |
| **[Google Fonts](https://fonts.google.com) & [Fontsource](https://fontsource.org)** | `git clone --depth 1 https://github.com/google/fonts.git` (`ofl/`, `apache/`) · `https://api.fontsource.org/v1/fonts` · `npm i @fontsource/*` | `OFL-1.1-no-RFN`, `OFL-1.1-RFN`, `Apache-2.0` | Commercial embedding, glyph subsetting (`hb-subset`/`pyftsubset`), and MSDF/SDF baking (`msdf-atlas-gen`) permitted. Skip `ufl/` (`Ubuntu-font-1.0`); rename OpenType `name` IDs `1,3,4,6,16,21` if modifying an `OFL-1.1-RFN` font; never sell modified fonts standalone. |
| **[Godot Shaders](https://godotshaders.com)** | Per-page snippet inspection only (no bulk API; do not scrape) | Per-shader: `CC0-1.0`, `MIT`, or **`GPL-3.0`** | Check per-shader license badge: **hard-block `GPL-3.0`!** License covers `.gdshader` code snippet only, **never** demo textures/sprites. |
| **Vendored `glsl-shader-toolkit` (`gokayfem/glsl-studies`)** | Vendored offline in `.agents/skills/glsl-shader-toolkit/` (`scripts/shader_vfx_pipeline.py toolkit-search` / `toolkit-assemble` / `toolkit-audit`) | `MIT` (all bundled helpers `MIT` / `CC0-1.0` / Public Domain) | 454 procedural GLSL ES 3.00 studies + composable SDF/wind/volume/caustic libs; zero rasters/executables. Gate any `> 3.0 Hz` flicker studies with `reduced_flash`/`u_vfx_flash_scale`, strip study ACES/gamma for scene-linear engine passes, and preserve `THIRD_PARTY_NOTICES.md` attribution. |
| **Vendored UI Craft Kits (`design-taste-frontend`, `unslop-anything`, `impeccable`, `emil-design-eng`, `make-interfaces-feel-better`, `web-design-guidelines`)** | Vendored offline in `.agents/skills/` (pure code/markdown; upstream web-scrapers `photos.mjs`/`icons.mjs`, `unslop-anything` `bin/install.js` + `research/` scrapers, & demo rasters stripped) | `MIT` & `Apache-2.0` (retain `LICENSE`/`NOTICE.md`) | All web/storefront imagery and icons must still flow through `scripts/asset_pipeline.py` (CC0/permissive) or `generate_image` + `scripts/visual_pipeline.py record-provenance` — never bypass `studio/ASSETS.md` via runtime scraping. |

> **Shadertoy Red-List Warning (`https://www.shadertoy.com/terms`):** Public Shadertoy shaders (including `Public + API` endpoints) default to **`CC-BY-NC-SA-3.0`** (Non-Commercial + ShareAlike), and porting GLSL to HLSL/WGSL/`.gdshader` remains a restricted derivative work. **Hard-block all Shadertoy code** unless the author explicitly wrote `// The MIT License` or `CC0` inside the GLSL header comment (e.g., specific Inigo Quilez MIT-headered reference primitives), and never extract Shadertoy built-in media channels.

---

### C. Game Audio (SFX, Foley, Ambience & Music)

| Source | Verified API / Archive Channel | SPDX / Terms | Auth, Rate Limits & Mandatory Ingestion Rules |
|---|---|---|---|
| **[Sonniss `#GameAudioGDC`](https://sonniss.com/gameaudiogdc)** | Official annual `.torrent` & multi-part HTTP archives (searchable index: `https://gamesounds.xyz`) | `LicenseRef-Sonniss-GDC-RoyaltyFree` | Hundreds of GB of broadcast WAVs: commercial, unlimited games, zero attribution, full DSP/layering modification allowed. **Forbidden:** standalone raw redistribution or AI/ML model training. |
| **[Kenney Audio](https://kenney.nl/assets/category:Audio)** | Direct `.zip` packs or *Kenney Game Assets All-in-1* | `CC0-1.0` | Clean first-party UI, impact, RPG, sci-fi, and casino SFX; zero attribution required. |
| **[LoC Citizen DJ](https://citizen-dj.labs.loc.gov/)** | Official curated bulk `.zip` WAV bundles | US Public Domain (`17 U.S.C. § 1401` pre-1923 & US Gov) | Built by Library of Congress Labs for commercial sampling/slicing. **Do not** scrape raw `loc.gov/collections/national-jukebox` outside Citizen DJ packs; verify non-US neighboring rights for global launches. |
| **[Freesound API v2](https://freesound.org/docs/api/)** | `GET https://freesound.org/apiv2/search/text/?filter=license:"Creative Commons 0"` (`Token` for previews; `OAuth2` for original `.wav`/`.flac`) | `CC0-1.0` *(strictly filtered!)* | **API ToS Alert (`freesound.org/help/tos_api/`):** Free API keys are restricted to **non-commercial use** (~60 req/min, ~2,000/day)—obtain commercial API permission from UPF/Freesound before commercial automation. Hard-block `CC-BY-NC*` and legacy `Sampling+ 1.0` (bans trailers!). Audit for ripped/Splice sample laundering. |
| **[Musopen](https://musopen.org)** | Manual filtered downloads (`CC0-1.0` / `PDM-1.0` only; daily caps) | Mixed (`CC0-1.0`, `PDM-1.0`, `CC-BY-NC`, `CC-BY-ND`) | Public-domain sheet music != public-domain recording! Reject `NC` and `ND` (forbids looping/stem edits). |
| **[Incompetech (Kevin MacLeod)](https://incompetech.com/music/royalty-free/licenses/)** | Direct downloads (`CC-BY-4.0` free w/ exact credit + `"modified"` note, or paid no-attribution license) | `CC-BY-4.0` / Paid Standard | **YouTube Content ID warning:** Streamers receive automated claims if descriptions lack credit—pair with a Streamer-Safe `CC0`/original music toggle. |

> **Audio Red-List & Offline Warnings:**
> - **BBC Sound Effects (`bbcsfx.acropolis.org.uk`) — HARD BLOCK:** Governed by the **BBC RemArc Licence** (strictly personal/educational/academic; commercial games must license via Pro Sound Effects).
> - **FreePD (`freepd.com`) — OFFLINE:** Permanently shut down; never scrape third-party copycat mirror domains that mix unverified non-CC0 tracks.

---

## 3. Critical Legal & IP Guardrails ("Copyright-Free" != "Liability-Free")

1. **`CC0-1.0` Section 4 Carve-Outs ([Legal Code](https://creativecommons.org/publicdomain/zero/1.0/legalcode))**:
   - `CC0` waives copyright and database rights **only**—it grants **zero trademark rights** (§4a: brand logos, PlayStation/Xbox/Switch controller symbols, sonic logos, vehicle trade dress), **zero patent rights** (§4a), **zero warranty against third-party infringement** (§4b), and **zero third-party publicity, privacy, voice-likeness, or underlying musical-composition rights** (§4c).
2. **UGC Ripped-Asset & Sample-Pack Laundering Defense**:
   - Self-declared `CC0` uploads on Sketchfab, OpenGameArt, Freesound, and itch.io are unvetted against AAA game archives (`.wem`, `.fsb`, ripped character meshes) and commercial sample EULAs (Splice, Boom Library, Kontakt, Omnisphere—which forbid re-uploading isolated one-shots as `CC0`).
   - **Rule**: Prefer **first-party verified catalogs** (Poly Haven, ambientCG, Kenney, Quaternius, KayKit, Sonniss, Google Fonts, Lucide/Phosphor/Tabler, Citizen DJ, Smithsonian CC0). For UGC portals, require contributor history/equipment metadata, reject anonymous "ripped/extracted" uploads, and apply transformative post-processing.
3. **Modification & Style-Cohesion Mandate (`PRODUCTION.md` Reference Frame)**:
   - Never drop raw multi-source assets directly into `game/` ("asset-flip" drift). Route every ingested asset to the owning craft specialist (`character_artist`, `environment_artist`, `ui_designer`, `technical_artist`, `audio_director`) to recolor to the subject-derived `OKLCH`/linear palette, unify texel density/outline thickness/roughness ranges, bake `ORM` textures, or layer/resynthesize audio to match the pinned reference frame.

---

## 4. Sanctioned Retrieval Hygiene & Provenance Schema

- **Protocol Discipline**: Parse `/robots.txt` (`RFC 9309`) before any HTTP request; honor `Disallow` and `Crawl-delay`; send an explicit studio `User-Agent`; obey `HTTP 429` + `Retry-After` with exponential backoff; **never** bypass CAPTCHAs, Cloudflare Turnstile, login walls, quotas, or paywalls (`itch.io`, `ShareTextures`, `Fab`, `Sketchfab`).
- **Immutable Provenance Manifest (`game/assets/manifest.spdx.json` + `game/THIRD_PARTY_NOTICES.txt`)**: Record every ingested asset at download time *before* modification:
  - `asset_id`, `source_portal`, `canonical_url`, `download_uri`, `retrieved_at_utc`
  - `raw_sha256`, `spdx_license` (validated against Tier 1–4 allowlist), `license_snapshot_sha256`
  - `author_attribution`, `trademark_or_rfn_notes`, `redistribution_scope` (`open_ok` vs `compiled_game_only`)
  - `derived_outputs` (mapping modified `.glb`/`.ktx2`/`.ogg`/`.ttf` build artifacts back to `raw_sha256`).

---

## 5. Studio Cross-Engine Asset Acquisition & Copying Stack (`scripts/asset_pipeline.py`)

This repository ships a zero-dependency Python 3 CLI (`scripts/asset_pipeline.py`, tested by `scripts/test_asset_pipeline.py`) so `asset_scraper` and downstream craft agents can search, fetch, **copy/clone variants**, convert locally via free Blender, and verify SPDX provenance across **Godot 4**, **Unity 6**, and **Unreal Engine 5** at `$0` cost—without locking into Patch's paid Cloud Blender or platform hosting:

| Engine (`--engine`) | Staged Asset Root (strictly inside `game/` per `studio/DEVOPS.md`) | 3D Format & Scale Contract | Normal Map & Collision Convention |
|---|---|---|---|
| **`godot`** (Godot 4.7+) | `game/assets/<type>/<snake_name>/` *(first-party original art under `game/assets/original/`)* | `.glb` / `.gltf` (`+Y` up, `1 unit = 1 m`, uncompressed for stock `GLTFDocument`) | OpenGL (`+Y`, skips `*NormalDX*`); `-col`, `-colonly`, `-convcolonly` suffixes; `.import`/`.uid` sidecars ignored by `verify` |
| **`unity`** (Unity 6) | `game/unity/Assets/ThirdParty/<Provider>/<Type>/<PascalName>/` | `.glb` (with free `com.unity.cloud.gltfast`) or `.fbx` (`1 unit = 1 m`) | OpenGL (`+Y`, skips `*NormalDX*`); URP/HDRP Mask Map or glTFast ORM; prefab `MeshCollider`; `.meta` sidecars ignored by `verify` |
| **`unreal`** (Unreal Engine 5) | `game/unreal/Content/ThirdParty/<Provider>/<Type>/<Prefix><PascalName>/` | `.glb` (UE5 Interchange native) or `.fbx` (`1 unit = 1 cm`, `100x` scale) | DirectX (`-Y`, auto-selects `*NormalDX*` / `nor_dx`; Interchange flips glTF `+Y`); `SM_`/`M_`/`T_` prefixes & `UCX_<Mesh>_00` hulls |
| **`web`** (Three.js / TypeScript / Vite) | `game/public/assets/<type>/<snake_name>/` | `.glb` / `.gltf` (`+Y` up, `1 unit = 1 m`; self-hosted DRACO / Meshopt / KTX2 decoders) | OpenGL (`+Y`, skips `*NormalDX*`); ORM + KTX2 BasisU; separate Rapier/Jolt-WASM collision hull metadata |
| **`custom`** (Self-Made / Custom Engine) | `game/assets/<type>/<snake_name>/` | `.glb` / `.gltf` / `.fbx` (`+Y` up, `1 unit = 1 m` default) | OpenGL (`+Y` default; declare `normal_convention` in `engine_manifest.json` if DirectX `-Y`); dedicated collision mesh or JSON hull |

**Standard Agent Commands (`$0`, stdlib only):**
- **Capability-aware search across sanctioned providers (`curated`, `patch`, `polyhaven`, `ambientcg`, `kenney`, `polypizza`, `smithsonian`, `sketchfab`; `ai=false` by default):**
  `python scripts/asset_pipeline.py search "knight" --provider curated --category character --rigged --animated --humanoid --license CC0-1.0`
  `python scripts/asset_pipeline.py search "dungeon" --provider curated --category building --modular-kit --license CC0-1.0`
  `python scripts/asset_pipeline.py search "crate" --provider all --type model --license CC0-1.0 --max-tris 5000`
- **Fetch into `assets_quarantine/` → stage into engine + auto-inspect rigs/VRM/clips/kits + log `manifest.spdx.json` & `THIRD_PARTY_NOTICES.txt`:**
  `python scripts/asset_pipeline.py fetch kenney:pirate-kit/crate.glb --provider patch --engine unreal --console-safe`
  `python scripts/asset_pipeline.py fetch ArmChair_01 --provider polyhaven --engine unity --format fbx --res 2k`
- **Ingest local packs, VRM/VN3/UCL/VRoid anime avatars, or licensed AI-generated assets (with `--seed`, `--c2pa`, `--license-terms`, `--lora-provenance`; rejects unsafe `.pkl`/`.ckpt` and HoYoverse/ripped/NC `.pmx`):**
  `python scripts/asset_pipeline.py ingest-local ./pack/knight.glb --id quaternius:knight_01 --type model --category character --license CC0-1.0 --author Quaternius --engine godot`
  `python scripts/asset_pipeline.py ingest-local ./pack/heroine.vrm --id vroid:heroine_01 --type model --category character --license LicenseRef-VRoid-Studio-Preset --license-terms ./terms/vroid_sheet.json --author StudioArt --engine godot`
  `python scripts/asset_pipeline.py ingest-local ./gen/hero_prop.glb --id studio:hero_prop_01 --type model --license LicenseRef-Studio-AI-Generated --ai-generated --generator-model TRELLIS.2 --seed 42 --c2pa ./gen/hero_prop.c2pa.json --trademark-notes "Original silhouette" --engine godot`
- **Inspect glTF/GLB/VRM skeleton profile, bone map, clips, ARKit-52 morphs, VRM `meta`, and kit grid bounds:**
  `python scripts/asset_pipeline.py inspect ./game/assets/models/knight_01/knight.glb --engine godot`
- **Retarget a CC0 humanoid animation library (e.g., Quaternius Universal Animation Library / KayKit) onto a fetched NPC via headless Blender (`bpy` + foot-slide & `rig_pipeline` check; refuses non-humanoid creatures):**
  `python scripts/asset_pipeline.py retarget-anim ./npc/hero.glb ./anim_lib/universal_humanoid.glb ./out/hero_animated.glb --engine godot --execute`
- **Normalize modular building/environment kits (`0.25/0.5/1/2/4 m` grid, floor-corner pivot, `-colonly`/`UCX_` collisions, LODs, emits `game/assets/kit_catalog.json`):**
  `python scripts/asset_pipeline.py normalize-kit ./pack/castle_kit/ --kit-name castle_kit --engine godot --grid-m 1.0 --output-catalog game/assets/kit_catalog.json`
- **Normalize mixed-source textures to the `M0` pinned reference frame (palette quantization, PBR `[30–240 sRGB]` clamp, texel-density check):**
  `python scripts/asset_pipeline.py normalize-style ./tex/albedo.png ./tex/albedo_m0.png --m0-ref ./art/m0_ref.json --surface-extent-m 1.0`
- **Build & query the local studio asset catalog (`game/assets/asset_catalog.json`) by category, tags, tris, rig/animation/kit flags, and license tier:**
  `python scripts/asset_pipeline.py catalog build --project-root .`
  `python scripts/asset_pipeline.py catalog query --project-root . --category character --rigged --animated --max-tier 3`
- **Copy/clone an asset across engines or into an editable variant (preserves `raw_sha256` → `derived_outputs` lineage):**
  `python scripts/asset_pipeline.py copy kenney:pirate-kit/crate.glb --engine unreal --as CrateRuined01`
- **Convert locally with free Blender (`GLB <-> FBX`, Unreal `100x` cm scale, `--ground-pivot`; never calls paid Cloud Blender):**
  `python scripts/asset_pipeline.py convert ./crate.glb ./SM_Crate.fbx --engine unreal --ground-pivot --asset-id kenney:pirate-kit/crate.glb`
- **Generate Project Director Legal Disclosure & Repercussions Report (mandatory in every PR/MR and LLM response whenever external or AI assets are pulled/ingested):**
  `python scripts/asset_pipeline.py legal-brief --project-root . --format markdown`
- **Audit 100% of files, hashes, SPDX allowlist, license snapshots, AI flags, non-empty `generator_model`, and notices (`policy_analyst` / `qa_lead` gate):**
  `python scripts/asset_pipeline.py verify --project-root . --mode ai_first_autonomous --console-safe`

---

## 6. Mandatory Project Director Asset-Pull Legal Alert & Derivative-Work Protocol (PRs & LLM Responses)

Every time `asset_scraper`, `hunyuan3d_specialist`, `ai_pipeline_artist`, or any specialist pulls, fetches, ingests, or stages an external or AI-generated asset, **`scripts/asset_pipeline.py`** attaches a `director_legal_flag` object to `manifest.spdx.json` and emits a stderr alert. Before reporting completion to the **Project Director (owner)** or opening a PR/MR (`.github/PULL_REQUEST_TEMPLATE.md` / `.gitlab/merge_request_templates/Default.md`), run **`python scripts/asset_pipeline.py legal-brief --format markdown`** and include the disclosure block explicitly answering:

1. **What assets were pulled & from where:** Asset ID, source portal/vendor, canonical URL, SPDX/vendor license, and Tier (`0–4`).
2. **Scraping & Redesign Legality (Derivative-Work Rule):**
   - **Can legally pull & redesign:** Tier 1 (`CC0-1.0`/PD — strip logos per `CC0` §4), Tier 2 (`MIT`/`Apache-2.0`/`ISC`/`OGA-BY` — keep notices), Tier 3 (`Sonniss`/`Fab`/`VRoid`/`VRM`/`VN3`/`UCL` — compiled game only, zero raw redistribution, zero AI training, no VRoid character-creator resale), Tier 4 (`CC-BY` — credit + `"modified"` + console DRM waiver; `OFL-1.1-RFN` — rename OpenType `name` tables), and Tier 0 commercial AI (`hy-3d-3.6` TokenHub ToS / `TRELLIS.2` MIT — Blender edits required for quality & USCO Part 2 authorship).
   - **NEVER legal to redesign/repaint:** Tier 5 assets (`NC`, `ND`, `SA`, `GPL`, ripped/datamined meshes, HoYoverse/Aplaybox fan `.pmx`/`.pmd`, unlicensed UGC). Modifying or retexturing an infringing/non-commercial mesh is still an **unlawful derivative work**—art *style* is not copyrightable, underlying meshes and textures are.
3. **What the Project Director must agree to or abide by:** Clickwrap/account ToS (e.g., Tencent Cloud International TokenHub ToS for `hy-3d-3.6`, Epic Fab/VRoid/VN3/UCL EULAs), required attributions in `game/THIRD_PARTY_NOTICES.txt` & in-game Legal screen, Steam Jan 2026 AI & EU AI Act Art. 50 (`C2PA`) disclosures.
4. **Legal repercussions if ignored & `policy_analyst` escalation:** DMCA takedown/delisting, automatic license termination, trademark liability, EU AI Act Art. 99(4) fines (up to €15M / 3% turnover), or EULA breach. All Tier 3, Tier 4, UGC portal (`Sketchfab`/`itch.io`/`BOOTH`/`VRoid Hub`/`OpenGameArt`/`Freesound`), trademark-noted, and AI-generated assets automatically set `requires_policy_analyst_review: true` for `policy_analyst` verification.

---

## 7. Unresolved & Jurisdiction-Dependent Items (Escalate to `policy_analyst` / Counsel)

- **Console DRM vs. `CC-BY-4.0` §2(a)(5)(B)**: Until qualified counsel signs off on a parallel-download cure or creator TPM waiver, restrict console-bound builds to Tier 1–3 licenses (`CC0-1.0`, `MIT`, `ISC`, `Apache-2.0`, `OFL-1.1`, `OGA-BY-3.0`, `Sonniss`, `Fab`).
- **Moral Rights (*Droit Moral*) & Pre-1923 Audio Territoriality**: Non-waivable moral rights in civil-law jurisdictions (France/Germany) prohibit defamatory distortion even under `CC0` fallback clauses, and US pre-1923 sound-recording public-domain rules (`17 U.S.C. § 1401`) can differ from non-US neighboring-rights terms on global releases.
