import os
import random
import bmesh
import bpy

from . import client


class RHINO_OT_ToggleConnect(bpy.types.Operator):
    bl_idname = "rhino.toggle_connect"
    bl_label = "Connect / Disconnect"
    bl_description = "Connect to or disconnect from the local Rhino 9 bridge server"

    def execute(self, context):
        wm = context.window_manager
        if wm.rhino_connected:
            client.stop_live_link()
            wm.rhino_connected = False
            wm.rhino_status_msg = "Disconnected"
            return {"FINISHED"}

        if client.ping(context):
            self.report({"INFO"}, f"Connected to Rhino 9 ({wm.rhino_doc_name})")
        else:
            self.report({"WARNING"}, wm.rhino_status_msg)
        return {"FINISHED"}


class RHINO_OT_Pull(bpy.types.Operator):
    bl_idname = "rhino.pull"
    bl_label = "Pull"
    bl_description = "Pull geometry from Rhino 9 into Blender"

    def execute(self, context):
        try:
            count = client.pull_scene(context, check_hash=False)
            self.report({"INFO"}, f"Pulled {count} object(s) from Rhino 9")
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class RHINO_OT_ToggleLiveLink(bpy.types.Operator):
    bl_idname = "rhino.toggle_live_link"
    bl_label = "Live"
    bl_description = "Toggle automatic Live Link synchronization with Rhino 9"

    def execute(self, context):
        wm = context.window_manager
        if wm.rhino_live_link:
            client.stop_live_link()
            wm.rhino_status_msg = "Live Link paused"
        else:
            client.start_live_link(context)
            wm.rhino_status_msg = "Live Link active"
        return {"FINISHED"}


class RHINO_OT_PushOutbox(bpy.types.Operator):
    bl_idname = "rhino.push_outbox"
    bl_label = "Push"
    bl_description = "Push Outbox collection (or selected meshes if Outbox is empty) to Rhino 9"

    def execute(self, context):
        wm = context.window_manager
        doc_name = wm.rhino_doc_name or "Untitled"
        outbox = bpy.data.collections.get(f"{doc_name} Outbox")
        objs = list(outbox.objects) if (outbox and len(outbox.objects) > 0) else list(context.selected_objects)
        try:
            count = client.push_objects(context, objs)
            self.report({"INFO"}, f"Pushed {count} object(s) to Rhino 9")
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class RHINO_OT_PushSelected(bpy.types.Operator):
    bl_idname = "rhino.push_selected"
    bl_label = "Push Selected"
    bl_description = "Send currently selected Blender mesh objects to Rhino 9"

    def execute(self, context):
        try:
            count = client.push_objects(context, context.selected_objects)
            self.report({"INFO"}, f"Pushed {count} selected object(s) to Rhino 9")
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class RHINO_OT_RebuildSelected(bpy.types.Operator):
    bl_idname = "rhino.rebuild_selected"
    bl_label = "Rebuild Selected"
    bl_description = "Re-tessellate or QuadRemesh selected Rhino objects in place"

    @classmethod
    def poll(cls, context):
        return (
            context.window_manager.rhino_connected
            and any("rhino_guid" in obj for obj in context.selected_objects)
        )

    def execute(self, context):
        try:
            count = client.refacet_selected(context)
            self.report({"INFO"}, f"Rebuilt {count} object(s)")
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class RHINO_OT_ResetRemeshConfig(bpy.types.Operator):
    bl_idname = "rhino.reset_remesh_config"
    bl_label = "Reset Remesh Config"
    bl_description = "Reset Tessellation & Remesh parameters to Medium defaults"

    def execute(self, context):
        scene = context.scene
        scene.prop_rhino_remesh_preset = "MEDIUM"
        scene.prop_rhino_face_type = "QUAD"
        scene.prop_rhino_grid_aspect = 1.0
        scene.prop_rhino_simple_planes = False
        scene.prop_rhino_qr_detect_hard_edges = True
        scene.prop_rhino_qr_preserve_edges = "1"
        return {"FINISHED"}


class RHINO_OT_CopyServerScript(bpy.types.Operator):
    bl_idname = "rhino.copy_server_script"
    bl_label = "Copy Script Path"
    bl_description = "Copy path of rhino9_bridge_server.py to clipboard for Rhino 9 ScriptEditor"

    def execute(self, context):
        script_path = os.path.join(os.path.dirname(__file__), "rhino9_bridge_server.py")
        context.window_manager.clipboard = script_path
        self.report({"INFO"}, f"Copied: {script_path}")
        return {"FINISHED"}


class SelectByRhinoFaceIDOperator(bpy.types.Operator):
    bl_idname = "rhino.select_face_id"
    bl_label = "Select Face"
    bl_description = "Select all polygons belonging to the active Rhino B-Rep face"

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.type == "MESH" and obj.mode == "EDIT"

    def execute(self, context):
        obj = context.active_object
        groups = obj.data.get("rhino_face_groups")
        if not groups:
            self.report({"WARNING"}, "No Rhino B-Rep face metadata on mesh")
            return {"CANCELLED"}

        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        selected_ids = {groups[f.index] for f in bm.faces if f.select and f.index < len(groups)}
        for f in bm.faces:
            if f.index < len(groups) and groups[f.index] in selected_ids:
                f.select = True
        bmesh.update_edit_mesh(obj.data)
        return {"FINISHED"}


class SelectByRhinoFaceIDEdgeOperator(bpy.types.Operator):
    bl_idname = "rhino.select_face_id_edge"
    bl_label = "Select Border"
    bl_description = "Select boundary edges between different Rhino B-Rep faces"

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.type == "MESH" and obj.mode == "EDIT"

    def execute(self, context):
        obj = context.active_object
        groups = obj.data.get("rhino_face_groups")
        if not groups:
            self.report({"WARNING"}, "No Rhino B-Rep face metadata on mesh")
            return {"CANCELLED"}

        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        for e in bm.edges:
            if len(e.link_faces) == 2:
                i0, i1 = e.link_faces[0].index, e.link_faces[1].index
                if i0 < len(groups) and i1 < len(groups) and groups[i0] != groups[i1]:
                    e.select = True
        bmesh.update_edit_mesh(obj.data)
        return {"FINISHED"}


class RhinoAutoMarkEdgesOperator(bpy.types.Operator):
    bl_idname = "rhino.auto_mark_edges"
    bl_label = "Mark Sharp"
    bl_description = "Mark B-Rep face borders as Sharp and UV Seams"

    @classmethod
    def poll(cls, context):
        return any(obj.type == "MESH" for obj in context.selected_objects)

    def execute(self, context):
        for obj in context.selected_objects:
            if obj.type != "MESH":
                continue
            groups = obj.data.get("rhino_face_groups")
            if not groups:
                continue
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bm.faces.ensure_lookup_table()
            for e in bm.edges:
                if len(e.link_faces) == 2:
                    i0, i1 = e.link_faces[0].index, e.link_faces[1].index
                    is_border = i0 < len(groups) and i1 < len(groups) and groups[i0] != groups[i1]
                    e.smooth = not is_border
                    e.seam = is_border
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.update()
        return {"FINISHED"}


class RhinoMergeUVSeams(bpy.types.Operator):
    bl_idname = "rhino.merge_uv_seams"
    bl_label = "Clean Seams"
    bl_description = "Clear UV seams on interior edges within the same Rhino B-Rep face"

    @classmethod
    def poll(cls, context):
        return any(obj.type == "MESH" for obj in context.selected_objects)

    def execute(self, context):
        for obj in context.selected_objects:
            if obj.type != "MESH":
                continue
            groups = obj.data.get("rhino_face_groups")
            if not groups:
                continue
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bm.faces.ensure_lookup_table()
            for e in bm.edges:
                if len(e.link_faces) == 2:
                    i0, i1 = e.link_faces[0].index, e.link_faces[1].index
                    if i0 < len(groups) and i1 < len(groups) and groups[i0] == groups[i1]:
                        e.seam = False
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.update()
        return {"FINISHED"}


class PaintRhinoFacesOperator(bpy.types.Operator):
    bl_idname = "rhino.paint_faces"
    bl_label = "Colorize B-Rep Faces"
    bl_description = "Assign distinct vertex colors per Rhino B-Rep face for visual inspection"

    @classmethod
    def poll(cls, context):
        return any(obj.type == "MESH" for obj in context.selected_objects)

    def execute(self, context):
        for obj in context.selected_objects:
            if obj.type != "MESH":
                continue
            mesh = obj.data
            groups = mesh.get("rhino_face_groups")
            if not groups:
                continue
            attr = mesh.color_attributes.get("RhinoFaces") or mesh.color_attributes.new(
                name="RhinoFaces", type="BYTE_COLOR", domain="CORNER"
            )
            palette = {}
            for poly in mesh.polygons:
                gid = groups[poly.index] if poly.index < len(groups) else 0
                if gid not in palette:
                    rng = random.Random(gid * 7919 + 17)
                    palette[gid] = (rng.uniform(0.2, 0.9), rng.uniform(0.2, 0.9), rng.uniform(0.2, 0.9), 1.0)
                col = palette[gid]
                for loop_idx in poly.loop_indices:
                    attr.data[loop_idx].color = col
            mesh.color_attributes.active_color = attr
            mesh.update()
        return {"FINISHED"}


CLASSES = (
    RHINO_OT_ToggleConnect,
    RHINO_OT_Pull,
    RHINO_OT_ToggleLiveLink,
    RHINO_OT_PushOutbox,
    RHINO_OT_PushSelected,
    RHINO_OT_RebuildSelected,
    RHINO_OT_ResetRemeshConfig,
    RHINO_OT_CopyServerScript,
    SelectByRhinoFaceIDOperator,
    SelectByRhinoFaceIDEdgeOperator,
    RhinoAutoMarkEdgesOperator,
    RhinoMergeUVSeams,
    PaintRhinoFacesOperator,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
