<p align="center">
  <img src="assets/banner.jpg" alt="Rhino 9 Bridge — Two-Way NURBS & SubD Bridge for Blender" width="560" />
</p>

<h1 align="center">Rhino 9 Bridge for Blender</h1>

<p align="center">
  <a href="https://github.com/krisppy/rhino-to-blender/releases/latest"><img src="https://img.shields.io/github/v/release/krisppy/rhino-to-blender?style=flat-square&color=f97316" alt="Latest Release" /></a>
  <img src="https://img.shields.io/badge/Blender-4.2%2B%20%7C%205.x-EA7600?style=flat-square&logo=blender&logoColor=white" alt="Blender 4.2+ / 5.x" />
  <img src="https://img.shields.io/badge/Rhino-9%20(CPython%203)-2563eb?style=flat-square" alt="Rhino 9" />
  <img src="https://img.shields.io/badge/License-GPL--3.0--or--later-blue?style=flat-square" alt="License" />
</p>

Two-way NURBS / SubD bridge between **Rhino 9** and **Blender** (4.2+) with Dual-Engine Tessellation & QuadRemesh.

> **Support Development ($3+ on Gumroad):** Rhino 9 Bridge is open-source (GPL-3.0). If it saves you time in your pipeline, please consider picking it up for **$3+ on [Gumroad](https://pkrisppy.gumroad.com/l/ystxcr)** — every purchase directly helps support ongoing maintenance and new free 3D tools.

## Cinema Slate Viewport UI
<p align="center">
  <img src="assets/rhino-n-panel.png" alt="Rhino 9 Bridge Cinema Slate Floating Card UI" width="320" />
</p>

- **Floating Viewport Card (`gpu` + `blf`):** Modern top-lit Charcoal Slate, Electric Cyan, and Warm Amber interface directly in the 3D Viewport with a 3-button transport bar (`Pull` / `Live` / `Push`), logarithmic `Scale Multiplier` slider (`0.001x–1000x` + click-to-type up to `10000x`), 1-click engine/preset/face chips, and animated hover tooltips.
- **Instant Classic Panel Toggle:** Switch between the Cinema Slate floating card and Blender's native 4-panel N-Panel in one click from the card footer or Add-on Preferences (with live Brightness, Corner Radius, and CTA Accent controls).

## Features
- **Two-Way Sync (Pull / Live / Push):** Pull geometry from Rhino 9 into Blender, enable **Live Link** for automatic updates, or **Push** Blender meshes / SubD back to Rhino 9.
- **Dual-Engine Tessellation & QuadRemesh:** Switch between `NURBS_GRID` and `QUAD_REMESH` presets (`Coarse`, `Medium`, `Fine`, or custom edge/chord/angle tolerances).
- **Auto Unit Scaling:** Automatically converts Rhino document units to Blender meters with an optional logarithmic scale multiplier.
- **B-Rep Face & Border Selection:** Adds Rhino B-Rep face and border selection tools to Blender's Edit Mode `Select Similar` menu.
- **Zero External Dependencies:** Communicates over local TCP (`127.0.0.1:19890`) using the bundled Rhino 9 CPython 3 bridge server script.

## Installation
1. Download the latest `rhino9-blender-addon-v1.5.2.zip` from [Releases](https://github.com/krisppy/rhino-to-blender/releases) (or zip the `rhino_bridge/` folder).
2. In **Blender**, go to **Edit → Preferences → Add-ons**.
3. Click the top-right drop-down (or **Install...**) → **Install from Disk...** and select the `.zip` file.
4. Enable **Import-Export: Rhino 9 Bridge**.

> [!IMPORTANT]
> **Restart Blender once after installing or upgrading** so the **Cinema Slate** floating viewport card initializes cleanly.

## Usage
1. In **Blender**, open the 3D Viewport sidebar (`N`) → **Rhino 9** tab.
2. Click the **Copy Server Script** icon next to the status bar (or open `rhino_bridge/rhino9_bridge_server.py`).
3. In **Rhino 9**, open the **ScriptEditor** (CPython 3), paste and run the server script once to start the local bridge server on `127.0.0.1:19890` (run again to stop).
4. Back in **Blender**, click the **Connect** icon, then use **Pull**, **Live**, or **Push**.

## Requirements
- **Blender** 4.2.0 or newer
- **Rhino 9** with ScriptEditor (CPython 3)

## Support, Feedback & Discussions
- **Bug Reports & Feature Requests:** Open a structured report in **[Issues](https://github.com/krisppy/rhino-to-blender/issues/new/choose)**.
- **Questions, Ideas & Show and Tell:** Join the community in **[Discussions](https://github.com/krisppy/rhino-to-blender/discussions)**.

## License
GNU General Public License v3.0 or later (`GPL-3.0-or-later`).
