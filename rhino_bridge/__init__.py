bl_info = {
    "name": "Rhino 9 Bridge",
    "author": "Kris Pruekvimolphan",
    "version": (1, 5, 1),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > Rhino 9",
    "description": "Two-way NURBS/SubD bridge between Rhino 9 and Blender with Dual-Engine Tessellation & QuadRemesh",
    "category": "Import-Export",
}

import importlib
import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    StringProperty,
)

if "cinema_ui" in locals():
    importlib.reload(client)
    importlib.reload(handler)
    importlib.reload(preferences)
    importlib.reload(operators)
    importlib.reload(updater)
    importlib.reload(cinema_ui)
    importlib.reload(ui)
else:
    from . import cinema_ui, client, handler, operators, preferences, ui, updater


def _on_remesh_preset_update(self, context):
    preset = self.prop_rhino_remesh_preset
    if preset == "COARSE":
        self.prop_rhino_min_edge = 0.005
        self.prop_rhino_max_edge = 0.100
        self.prop_rhino_chord_tol = 0.010
        self.prop_rhino_angle_tol = 25.0
        self.prop_rhino_qr_target_count = 800
        self.prop_rhino_qr_adaptive_size = 35.0
    elif preset == "MEDIUM":
        self.prop_rhino_min_edge = 0.002
        self.prop_rhino_max_edge = 0.050
        self.prop_rhino_chord_tol = 0.005
        self.prop_rhino_angle_tol = 15.0
        self.prop_rhino_qr_target_count = 2500
        self.prop_rhino_qr_adaptive_size = 50.0
    elif preset == "FINE":
        self.prop_rhino_min_edge = 0.0005
        self.prop_rhino_max_edge = 0.015
        self.prop_rhino_chord_tol = 0.001
        self.prop_rhino_angle_tol = 8.0
        self.prop_rhino_qr_target_count = 8000
        self.prop_rhino_qr_adaptive_size = 70.0


def _menu_select_similar(self, context):
    if context.active_object and "rhino_guid" in context.active_object:
        self.layout.separator()
        self.layout.operator("rhino.select_face_id", text="Select Rhino B-Rep Face(s)")
        self.layout.operator("rhino.select_face_id_edge", text="Select Rhino B-Rep Border")


SCENE_PROPS = {
    # Sync & Scale
    "prop_rhino_only_visible": BoolProperty(
        name="Only Visible",
        description="Sync only visible objects from Rhino",
        default=True,
    ),
    "prop_rhino_only_selected": BoolProperty(
        name="Only Selected",
        description="Sync only selected objects from Rhino",
        default=False,
    ),
    "prop_rhino_auto_scale": BoolProperty(
        name="Auto (Doc -> m)",
        description="Convert Rhino document units to Blender meters first, then apply Scale multiplier",
        default=True,
    ),
    "prop_rhino_unit_scale": FloatProperty(
        name="Scale",
        description="Scale multiplier (e.g. 1.0 = real-world size when Auto is ON, 100 = 100x larger)",
        default=1.0,
        min=0.0001,
        max=10000.0,
        precision=2,
    ),
    "prop_rhino_mesh_quality": EnumProperty(
        name="Mesh Quality",
        description="Default Rhino tessellation preset for standard Pull / Live sync",
        items=[
            ("FAST", "Fast (Draft)", "Coarse fast tessellation for quick previews"),
            ("BALANCED", "Balanced (B-Rep Faces)", "Clean per-face NURBS tessellation"),
            ("SMOOTH", "Smooth (High)", "Dense tessellation for hero renders"),
        ],
        default="BALANCED",
    ),
    "prop_rhino_preserve_quads": BoolProperty(
        name="Preserve Quads",
        description="Keep native Rhino quads and join coplanar triangles per B-Rep face",
        default=True,
    ),
    "prop_rhino_subsurf_to_subd": BoolProperty(
        name="Subsurf -> Rhino SubD",
        description="Send Blender meshes with Subdivision modifier as Rhino SubD cages",
        default=True,
    ),
    # Tessellation & Remesh
    "prop_rhino_remesh_engine": EnumProperty(
        name="Engine",
        description="Rhino re-meshing engine used by Rebuild Selected",
        items=[
            ("NURBS_GRID", "NURBS Grid", "Uniform UV quad grid with exact NURBS split normals & B-Rep Face IDs"),
            ("QUAD_REMESH", "QuadRemesh", "Rhino 9 native QuadRemeshBrep for 100% pure quad topology"),
        ],
        default="NURBS_GRID",
    ),
    "prop_rhino_remesh_preset": EnumProperty(
        name="Preset",
        description="Quick density presets for Tessellation & Remesh",
        items=[
            ("COARSE", "Coarse", "Low-poly draft density"),
            ("MEDIUM", "Medium", "Balanced production density"),
            ("FINE", "Fine", "High-density hero mesh"),
        ],
        default="MEDIUM",
        update=_on_remesh_preset_update,
    ),
    "prop_rhino_face_type": EnumProperty(
        name="Faces",
        description="Output polygon type for NURBS Grid tessellation",
        items=[
            ("QUAD", "Quads", "Quad-dominant grid"),
            ("TRI", "Tris", "Pure triangles"),
            ("NGON", "N-Gons", "Dissolve planar interior edges into clean N-gons"),
        ],
        default="QUAD",
    ),
    "prop_rhino_min_edge": FloatProperty(
        name="Min Edge",
        description="Minimum edge length (Blender meters)",
        default=0.002,
        min=0.0,
        max=10.0,
        precision=4,
        subtype="DISTANCE",
    ),
    "prop_rhino_max_edge": FloatProperty(
        name="Max Edge",
        description="Maximum edge length (Blender meters)",
        default=0.050,
        min=0.0,
        max=100.0,
        precision=4,
        subtype="DISTANCE",
    ),
    "prop_rhino_chord_tol": FloatProperty(
        name="Chord Tol",
        description="Maximum distance from mesh edge to true NURBS surface (Blender meters)",
        default=0.005,
        min=0.0,
        max=1.0,
        precision=5,
        subtype="DISTANCE",
    ),
    "prop_rhino_angle_tol": FloatProperty(
        name="Angle",
        description="Maximum surface normal angle deviation in degrees",
        default=15.0,
        min=1.0,
        max=90.0,
        precision=1,
    ),
    "prop_rhino_grid_aspect": FloatProperty(
        name="Aspect",
        description="Target quad aspect ratio (1.0 = square grid)",
        default=1.0,
        min=0.0,
        max=10.0,
        precision=2,
    ),
    "prop_rhino_simple_planes": BoolProperty(
        name="Simple Planes",
        description="Use minimal triangles on flat faces instead of a uniform quad grid",
        default=False,
    ),
    # QuadRemesh parameters
    "prop_rhino_qr_target_count": IntProperty(
        name="Target Quads",
        description="Target number of quad faces for QuadRemesh",
        default=2500,
        min=50,
        max=200000,
    ),
    "prop_rhino_qr_adaptive_size": FloatProperty(
        name="Adaptive %",
        description="Curvature adaptivity (0 = uniform quads, 100 = smaller quads at details)",
        default=50.0,
        min=0.0,
        max=100.0,
        precision=1,
    ),
    "prop_rhino_qr_detect_hard_edges": BoolProperty(
        name="Hard Edges",
        description="Detect and preserve sharp feature edges (>30 deg)",
        default=True,
    ),
    "prop_rhino_qr_preserve_edges": EnumProperty(
        name="B-Rep Edges",
        description="Retain Rhino polysurface sub-face boundaries",
        items=[
            ("0", "Off", "Ignore B-Rep sub-face boundaries"),
            ("1", "Smart", "Retain meaningful B-Rep boundaries"),
            ("2", "Strict", "Retain all B-Rep boundaries"),
        ],
        default="1",
    ),
}

WM_PROPS = {
    "rhino_connected": BoolProperty(name="Connected", default=False),
    "rhino_live_link": BoolProperty(name="Live Link", default=False),
    "rhino_host": StringProperty(name="Host", default="127.0.0.1"),
    "rhino_port": IntProperty(name="Port", default=19890, min=1024, max=65535),
    "rhino_doc_name": StringProperty(name="Document", default=""),
    "rhino_status_msg": StringProperty(name="Status", default="Disconnected"),
    "rhino_last_sync_count": IntProperty(name="Last Sync Count", default=0),
    "rhino_last_sync_time": StringProperty(name="Last Sync Time", default=""),
}


def register():
    for name, prop in SCENE_PROPS.items():
        setattr(bpy.types.Scene, name, prop)
    for name, prop in WM_PROPS.items():
        setattr(bpy.types.WindowManager, name, prop)

    preferences.register()
    operators.register()
    ui.register()
    cinema_ui.register()
    bpy.types.VIEW3D_MT_edit_mesh_select_similar.append(_menu_select_similar)

    def _auto_upd_enabled():
        addon = bpy.context.preferences.addons.get(__package__)
        return bool(addon and getattr(addon.preferences, "auto_check_updates", True))

    updater.schedule_startup_check(_auto_upd_enabled)


def unregister():
    cinema_ui.unregister()
    client.stop_live_link()
    bpy.types.VIEW3D_MT_edit_mesh_select_similar.remove(_menu_select_similar)
    ui.unregister()
    operators.unregister()
    preferences.unregister()

    for name in WM_PROPS:
        if hasattr(bpy.types.WindowManager, name):
            delattr(bpy.types.WindowManager, name)
    for name in SCENE_PROPS:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
