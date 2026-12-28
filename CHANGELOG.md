# Changelog

## Unreleased

### Fixed

- HDRs and materials convert for Godot again. Blendkit Client 1.14 no longer
  runs the plugin's conversion scripts, so the plugin now runs Blender itself.
- Starting the Client no longer logs a `CANT_CONNECT` warning when no Client is
  running yet.

## 0.7.3 - 2026-12-22

### Changed

- Update the Blendkit Client from 1.13.6 to 1.14.0.

### Fixed

- A network or server error while renewing your login no longer logs you out.
  The Blendkit menu shows when searches run without your login.
- A download that finishes while the editor starts up no longer gets stuck at
  **Importing…**.

## 0.7.2 - 2026-10-14

Hotfix for assets not loading under specific circumstances.

### Fixed

- In a tall gallery, e.g. fullscreen, new results fill the view again after
  you scroll down and switch the asset type or search again.

## 0.7.1 - 2026-10-14

Most HDRs and materials now work in Godot out of the box, and the gallery
feels more like blendkit.com, with improved UX, robustness and performance.

### Added

- Materials download as ready-to-use Godot materials that fit any mesh, and
  HDRs as EXRs Godot can read. Both need Blender, which is found
  automatically.
- Clean download names without UUIDs, e.g. `models/chair/chair_gltf_godot.glb`.
  Newer versions replace older ones, so scenes keep working.
- **Hide procedural**, **Animated** and **Rigged** filters.
- Click an author in asset details to see all their assets.
- Asset details show the formats already downloaded, and **Show File**
  reveals them.

### Changed

- Search results load more as you scroll, replacing the page buttons.
- Asset details and **Sort** options match blendkit.com.
- Plans show in the Blendkit colors, with Free and Full Plan badges on the
  previews.
- The gallery is faster: thumbnails decode as needed, and downloads share
  editor rescans.

### Fixed

- Projects can hold several formats of one asset, e.g. glTF and .blend.
- Downloads no longer fail with a 404 when the asset has been updated on
  Blendkit since the search.

## 0.7.0 - 2026-10-12

The plugin moves into a new **Blendkit** main screen tab in the Godot editor,
with a built-in asset browser, project assets, integrated settings, login,
Blender import setup and more.

A web browser is no longer required; it's only needed for the optional login.
Relying on the Send to Godot button in modern browsers was the biggest pain
point, and the built-in asset browser now makes it unnecessary 😎

This release is packed with new features and polish, including UI that follows
Godot conventions: a huge leap forward in usability 🥳

### Added

- **Blendkit** tab in the editor's top bar, next to **Asset Store**: search
  Blendkit assets with filters, page through thumbnails, open asset details,
  and download assets straight into `bk_assets/`.
- **Polygons** filter for models and printables: a range slider from 0 to ∞
  with Min and Max boxes for exact counts and **Any** to clear it. The active
  filter reads **Any**, **> 1k**, **< 10k** or **10 - 10k**.
- Project assets: the download toggle next to the search bar switches the
  **Blendkit** tab to assets downloaded to the project, with a local search
  and **Show in FileSystem**.
  Asset folders found in `bk_assets/` are looked up on blendkit.com and cached
  in `.godot/blendkit/`, so nothing is added to the project. Switching back
  with the toggle or **Browse Blendkit** below the assets restores the
  previous search instantly.
- Blendkit menu at the end of the search bar, opened by the Blendkit logo with
  a Client status dot and **⋮**: Client status and switch, account (avatar,
  name, email and plan, or **Log In…** and **Sign Up…**), **Settings**, and
  links to blendkit.com, **User Guide**, **README & Sources** and the issue
  tracker.
- Optional login: **Log In…** in the Blendkit menu logs in through the
  browser like the Blender add-on, turning the Client on if needed. With a
  Full Plan account, Full Plan assets download straight into the project.
- **Blender Import** line in **Settings** shows how Godot imports .blend
  files and warns when Blender isn't set up. Clicking it opens a dialog to
  choose between **Don't import .blend** and **Native .blend import**. Native
  import needs Blender: **Detect** finds it, or set it with a file picker;
  Apply stays disabled until Blender works. **Apply & Restart** restarts the
  editor, since Godot sets up .blend import on startup.
- Downloads are staged in `bk_assets/.downloads/` and moved into place once
  complete, so Godot no longer tries to import partial files.
- Plugin and Client versions at the bottom of the Blendkit menu.

### Changed

- Use official signed Blendkit Client binaries v1.13.6 from standalone
  [bk_client](https://github.com/BlenderKit/bk_client) releases.
- **Model Format** options are renamed to **Blender (.blend)** and **glTF
  (.glb)**, both in the settings and in the **Blendkit** tab's Format filter.
- **Model Format** now defaults to **Blender (.blend)** instead of glTF.
  Projects that never changed it switch to .blend downloads; set it back to
  **glTF (.glb)** in **Settings** if you prefer glTF.
- **Auto** resolution now downloads 2K textures instead of the original
  full-resolution .blend.
- Settings are saved to Godot's **Project Settings** and **Editor Settings**
  under **Blendkit**, where they can be edited too. Download directory, Model
  Format and Resolution are per project in `project.godot`, shared with the
  team. Client Port, Log Level and the Client switch stay in your editor
  settings. Model Format and Resolution set in older versions are migrated.

### Removed

- The **Blendkit** dock next to **Inspector**. Its status and Client switch
  moved to the Blendkit menu, its settings to **Settings** in that menu, and
  download progress to the asset thumbnails and details.

## 0.6.1 - 2026-07-01

Tiny bugfix release to remove harmless Warning on startup for good.

### Changed

- No more `invalid UID` warning when the plugin loads: the resource `.uid`
  files were missing from the release archive, so Godot couldn't resolve
  UIDs and fell back to text paths. They are now shipped with the plugin.

## 0.6.0 - 2026-07-01

Major bugfix release ensuring compatibility with the new `blendkit.com` domain
and improving Client handling.

**Please upgrade** by removing the old `addons/blendkit/` directory and
unpacking the latest version.

You can now use the **Godot Asset Store** tab in Godot 4.7+ to install the plugin.

### Changed

- Use official signed Client binaries (v1.9.2) which include
  upstream fixes needed to work with new `blendkit.com` domain.
- Skip outdated Clients left running by other integrations and start the
  bundled Client instead, picking another known port if needed.

### Added

- The plugin is now available from the new **Godot Asset Store** included in
  Godot 4.7 and newer.
- Always use the highest-version Client binary, and warn if multiple versions
  are present — usually a sign the plugin was unpacked over an old copy instead
  of a clean reinstall.
- CI now tests the **Send to Godot** button on Linux and Windows to ensure
  better long-term stability.

## 0.5.2 - 2026-06-24

Utility release which adds `addons/blendkit/LICENSE` to comply with
Godot Asset Store requirements.

No functional changes.

### Added

- Include `LICENSE` in the `addons/blendkit/` directory so it ships with the
  addon. The root `LICENSE` remains the source of truth and is synced into the
  addon directory on build.

## 0.5.1 - 2026-06-22

Bugfix release for the `blenderkit.com` -> `blendkit.com` migration.

Older Clients (<= 1.9.0) will get CORS errors in the browser from `blendkit.com`
leading to the **Send to Godot** button not showing.

**Please upgrade** by removing old `addons/blendkit` directory and
unpacking the latest version.

### Changed

- Patched Client to send correct CORS for `blendkit.com`.

### Added

- New End-to-End (E2E) CI using Playwright which ensures the elusive **Send to Godot**
  button shows in a browser and triggers asset download in Godot. This is quite
  a comprehensive test of the entire stack which should hopefully bring
  more stability to the addon and detect breakages in production automatically.

## 0.5.0 - 2026-06-11

Renamed to **Blendkit** and improved Client connection stability.

### Changed

- New plugin name: **Blendkit**
  - New plugin directory: `addons/blendkit/`
  - On upgrade just delete old dir: `addons/blenderkit/`
- Improved Client discovery, connection stability, and state flow.
- Properly display reported Client's version.
- Suppress occasional harmless warning when Godot window got suspended.

## 0.4.2 - 2026-03-04

Tiny bugfix release to remove harmless Warning on startup.

### Changed

- Remove script uid reference which was causing a harmless warning. Just Godot things.

## 0.4.1 - 2026-03-03

Small bugfix/polish release improving Wayland integration.

### Added

- Add "Auto" and "Original" resolution options
- Unsubscribe from Client when disabled or in error state

### Changed

- Improve Client integration with high latency clients
  - This fixes disconnects on Wayland when Godot editor isn't visible
- Change default Log Level to INFO and clean up Output
- Fix alignment of the version label with docs links
