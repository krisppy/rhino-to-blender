import bpy

from . import cinema_ui


class RHINO_OT_SwitchToCard(bpy.types.Operator):
    bl_idname = "rhino.switch_to_card"
    bl_label = "Cinema Card UI"
    bl_description = "Switch to the Cinema Slate floating viewport card interface"

    def execute(self, context):
        prefs = cinema_ui._get_prefs(context)
        if prefs is not None:
            prefs.ui_style = "CARD"
        cinema_ui._STATE["failed"] = None
        if cinema_ui._STATE.get("handle") is None:
            cinema_ui.register_card()
        cinema_ui._tag_redraw_all()
        return {"FINISHED"}


class RHINO_PT_CardHostPanel(bpy.types.Panel):
    """Transparent tab host active only while the Cinema Slate floating card is on."""
    bl_idname = "RHINO_PT_CardHostPanel"
    bl_label = "Rhino 9"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Rhino 9"
    bl_options = {"HIDE_HEADER"}

    @classmethod
    def poll(cls, context):
        return cinema_ui.is_card_active(context)

    def draw(self, context):
        cinema_ui.note_panel_drawn(context)


class RHINO_PT_MainPanel(bpy.types.Panel):
    bl_label = "Rhino 9 Bridge (v1.4.3)"
    bl_idname = "RHINO_PT_MainPanel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Rhino 9"

    @classmethod
    def poll(cls, context):
        return not cinema_ui.is_card_active(context)

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        wm = context.window_manager

        layout.operator("rhino.switch_to_card", text="Switch to Cinema Card", icon="WINDOW")

        if cinema_ui._STATE.get("failed"):
            err_box = layout.box()
            err_box.label(text="Cinema Card fallback active:", icon="ERROR")
            err_box.label(text=str(cinema_ui._STATE["failed"])[:64])

        # Compact status pill row
        box = layout.box()
        row = box.row(align=True)
        status_icon = "RADIOBUT_ON" if wm.rhino_connected else "RADIOBUT_OFF"
        doc_label = wm.rhino_doc_name if wm.rhino_connected else "Offline"
        row.label(text=doc_label, icon=status_icon)
        row.operator("rhino.copy_server_script", text="", icon="COPYDOWN")
        row.operator(
            "rhino.toggle_connect",
            text="",
            icon="QUIT" if wm.rhino_connected else "PLUGIN",
            depress=wm.rhino_connected,
        )

        if wm.rhino_connected and wm.rhino_status_msg:
            sub = box.row()
            sub.scale_y = 0.8
            sub.label(text=wm.rhino_status_msg, icon="INFO")

        # 3-button horizontal transport bar
        transport = layout.row(align=True)
        transport.scale_y = 1.35
        transport.enabled = wm.rhino_connected
        transport.operator("rhino.pull", text="Pull", icon="IMPORT")
        transport.operator(
            "rhino.toggle_live_link",
            text="Live",
            icon="PAUSE" if wm.rhino_live_link else "PLAY",
            depress=wm.rhino_live_link,
        )
        transport.operator("rhino.push_outbox", text="Push", icon="EXPORT")

        # Scale bar directly beneath Pull / Live / Push
        scale_split = layout.split(factor=0.42, align=True)
        scale_split.prop(scene, "prop_rhino_auto_scale", text="Auto (m)", toggle=True)
        scale_split.prop(scene, "prop_rhino_unit_scale", text="Scale")


class RHINO_PT_TessellationPanel(bpy.types.Panel):
    bl_label = "Tessellation & Remesh"
    bl_idname = "RHINO_PT_TessellationPanel"
    bl_parent_id = "RHINO_PT_MainPanel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Rhino 9"
    bl_order = 2

    @classmethod
    def poll(cls, context):
        return not cinema_ui.is_card_active(context)

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        wm = context.window_manager

        row = layout.row(align=True)
        row.prop(scene, "prop_rhino_remesh_engine", expand=True)

        row = layout.row(align=True)
        row.prop(scene, "prop_rhino_remesh_preset", expand=True)

        if scene.prop_rhino_remesh_engine == "NURBS_GRID":
            row = layout.row(align=True)
            row.prop(scene, "prop_rhino_face_type", expand=True)

            col = layout.column(align=True)
            r1 = col.row(align=True)
            r1.prop(scene, "prop_rhino_min_edge", text="Min")
            r1.prop(scene, "prop_rhino_max_edge", text="Max")

            r2 = col.row(align=True)
            r2.prop(scene, "prop_rhino_chord_tol", text="Tol")
            r2.prop(scene, "prop_rhino_angle_tol", text="Angle°")

            r3 = col.row(align=True)
            r3.prop(scene, "prop_rhino_grid_aspect", text="Aspect")
            r3.prop(scene, "prop_rhino_simple_planes", text="Simple Planes", toggle=True)
        else:
            col = layout.column(align=True)
            r1 = col.row(align=True)
            r1.prop(scene, "prop_rhino_qr_target_count", text="Quads")
            r1.prop(scene, "prop_rhino_qr_adaptive_size", text="Adapt %")

            r2 = col.row(align=True)
            r2.prop(scene, "prop_rhino_qr_detect_hard_edges", text="Hard Edges", toggle=True)
            r2.prop(scene, "prop_rhino_qr_preserve_edges", text="")

        sel_rhino = sum(1 for o in context.selected_objects if "rhino_guid" in o)
        act = layout.row(align=True)
        act.scale_y = 1.25
        act.enabled = wm.rhino_connected and sel_rhino > 0
        act.operator(
            "rhino.rebuild_selected",
            text=f"Rebuild Selected ({sel_rhino})",
            icon="MOD_REMESH",
        )
        reset_row = act.row(align=True)
        reset_row.enabled = True
        reset_row.operator("rhino.reset_remesh_config", text="", icon="LOOP_BACK")


class RHINO_PT_SyncOptionsPanel(bpy.types.Panel):
    bl_label = ""
    bl_idname = "RHINO_PT_SyncOptionsPanel"
    bl_parent_id = "RHINO_PT_MainPanel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Rhino 9"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 1

    @classmethod
    def poll(cls, context):
        return not cinema_ui.is_card_active(context)

    def draw_header(self, context):
        scene = context.scene
        scope_txt = "Sel" if scene.prop_rhino_only_selected else "All"
        quad_txt = "Quads" if scene.prop_rhino_preserve_quads else "Tris"
        self.layout.label(text=f"Sync Options  ({scope_txt} · {quad_txt})")

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        wm = context.window_manager

        row = layout.row(align=True)
        row.prop(scene, "prop_rhino_only_visible", toggle=True)
        row.prop(scene, "prop_rhino_only_selected", toggle=True)

        row = layout.row(align=True)
        row.prop(scene, "prop_rhino_mesh_quality", text="")
        row.prop(scene, "prop_rhino_preserve_quads", text="Quads", toggle=True)

        row = layout.row(align=True)
        row.prop(scene, "prop_rhino_subsurf_to_subd", text="Subsurf → SubD", toggle=True)
        push_sel = row.row(align=True)
        push_sel.enabled = wm.rhino_connected
        push_sel.operator("rhino.push_selected", text="Push Sel", icon="EXPORT")


class RHINO_PT_BrepToolsPanel(bpy.types.Panel):
    bl_label = "B-Rep Tools"
    bl_idname = "RHINO_PT_BrepToolsPanel"
    bl_parent_id = "RHINO_PT_MainPanel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Rhino 9"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 3

    @classmethod
    def poll(cls, context):
        return not cinema_ui.is_card_active(context)

    def draw(self, context):
        layout = self.layout
        grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        grid.operator("rhino.select_face_id", text="Select Face", icon="FACESEL")
        grid.operator("rhino.select_face_id_edge", text="Select Border", icon="EDGESEL")
        grid.operator("rhino.auto_mark_edges", text="Mark Sharp", icon="SHARPCURVE")
        grid.operator("rhino.merge_uv_seams", text="Clean Seams", icon="UV_EDGESEL")

        layout.operator("rhino.paint_faces", text="Colorize B-Rep Faces", icon="BRUSH_DATA")


CLASSES = (
    RHINO_OT_SwitchToCard,
    RHINO_PT_CardHostPanel,
    RHINO_PT_MainPanel,
    RHINO_PT_SyncOptionsPanel,
    RHINO_PT_TessellationPanel,
    RHINO_PT_BrepToolsPanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
