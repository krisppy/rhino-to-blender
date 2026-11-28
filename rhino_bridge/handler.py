import base64
import math
import struct
import bmesh
import bpy


class SceneHandler:
    @staticmethod
    def _get_or_create_collection(name: str, parent=None):
        col = bpy.data.collections.get(name)
        if col is None:
            col = bpy.data.collections.new(name)
            if parent is None:
                bpy.context.scene.collection.children.link(col)
            else:
                parent.children.link(col)
        elif parent is not None and col.name not in parent.children:
            parent.children.link(col)
        return col

    @staticmethod
    def _ensure_hierarchy(doc_name: str, layer_path: str):
        root = SceneHandler._get_or_create_collection("Rhino")
        doc_col = SceneHandler._get_or_create_collection(doc_name or "Untitled", root)
        inbox = SceneHandler._get_or_create_collection(f"{doc_name or 'Untitled'} Inbox", doc_col)
        SceneHandler._get_or_create_collection(f"{doc_name or 'Untitled'} Outbox", doc_col)

        target = inbox
        if layer_path:
            for part in layer_path.split("::"):
                part = part.strip()
                if part:
                    target = SceneHandler._get_or_create_collection(part, target)
        return target

    @staticmethod
    def _find_object_by_guid(guid: str):
        for obj in bpy.data.objects:
            if obj.get("rhino_guid") == guid:
                return obj
        return None

    @staticmethod
    def _decode_geometry(obj_data: dict, scale: float):
        verts_raw = base64.b64decode(obj_data["verts_b64"])
        verts_flat = struct.unpack(f"<{len(verts_raw) // 4}f", verts_raw)
        verts = [
            (verts_flat[i] * scale, verts_flat[i + 1] * scale, verts_flat[i + 2] * scale)
            for i in range(0, len(verts_flat), 3)
        ]

        normals = []
        if obj_data.get("normals_b64"):
            norm_raw = base64.b64decode(obj_data["normals_b64"])
            norm_flat = struct.unpack(f"<{len(norm_raw) // 4}f", norm_raw)
            normals = [
                (norm_flat[i], norm_flat[i + 1], norm_flat[i + 2])
                for i in range(0, len(norm_flat), 3)
            ]

        idx_raw = base64.b64decode(obj_data["indices_b64"])
        indices = struct.unpack(f"<{len(idx_raw) // 4}i", idx_raw)

        faces = []
        if obj_data.get("sizes_b64"):
            sizes_raw = base64.b64decode(obj_data["sizes_b64"])
            sizes = struct.unpack(f"<{len(sizes_raw) // 4}i", sizes_raw)
            cursor = 0
            for sz in sizes:
                faces.append(indices[cursor : cursor + sz])
                cursor += sz
        else:
            for i in range(0, len(indices), 3):
                faces.append(indices[i : i + 3])

        face_groups = obj_data.get("face_groups", [])
        return verts, normals, faces, face_groups

    @staticmethod
    def _convert_mesh_tris_to_quads_preserving_attrs(mesh, face_groups, mode="QUAD"):
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.faces.ensure_lookup_table()
        bm.edges.ensure_lookup_table()

        group_layer = bm.faces.layers.int.new("temp_rhino_group")
        for idx, f in enumerate(bm.faces):
            f[group_layer] = face_groups[idx] if idx < len(face_groups) else 0

        for e in bm.edges:
            if len(e.link_faces) == 2:
                g0 = e.link_faces[0][group_layer]
                g1 = e.link_faces[1][group_layer]
                e.seam = (g0 != g1)
                e.smooth = (g0 == g1)
            else:
                e.seam = True
                e.smooth = False

        if mode == "QUAD":
            bmesh.ops.join_triangles(
                bm,
                faces=bm.faces[:],
                cmp_seam=True,
                cmp_sharp=False,
                angle_face_threshold=1.5708,
                angle_shape_threshold=1.5708,
            )
        elif mode == "NGON":
            bmesh.ops.dissolve_limit(
                bm,
                angle_limit=math.radians(5.0),
                use_dissolve_boundaries=False,
                verts=bm.verts[:],
                edges=[e for e in bm.edges if not e.seam],
                delimit={"SEAM"},
            )

        bm.faces.ensure_lookup_table()
        new_groups = [f[group_layer] for f in bm.faces]
        bm.faces.layers.int.remove(group_layer)

        for e in bm.edges:
            e.seam = False

        bm.to_mesh(mesh)
        bm.free()
        return new_groups

    @staticmethod
    def populate_mesh_with_normals(
        mesh,
        verts,
        normals,
        faces,
        face_groups,
        preserve_quads=True,
        force_face_type=None,
        is_quad_remesh=False,
    ):
        mesh.clear_geometry()
        mesh.from_pydata(verts, [], faces)
        mesh.update()

        target_mode = force_face_type or ("QUAD" if preserve_quads else "TRI")
        final_groups = face_groups

        if not is_quad_remesh and target_mode in ("QUAD", "NGON"):
            final_groups = SceneHandler._convert_mesh_tris_to_quads_preserving_attrs(
                mesh, face_groups, mode=target_mode
            )

        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        if normals and len(normals) == len(mesh.vertices):
            try:
                mesh.normals_split_custom_set_from_vertices(normals)
            except Exception:
                pass

        mesh["rhino_face_groups"] = final_groups
        mesh.update()

    @staticmethod
    def apply_objects(
        context,
        doc_name: str,
        objects_data: list,
        unit_scale=1.0,
        preserve_quads=True,
        force_face_type=None,
        is_quad_remesh=False,
    ) -> int:
        count = 0
        for obj_data in objects_data:
            guid = obj_data["guid"]
            name = obj_data.get("name") or f"Rhino_{guid[:8]}"
            layer_path = obj_data.get("layer", "")

            verts, normals, faces, face_groups = SceneHandler._decode_geometry(
                obj_data, unit_scale
            )
            if not verts or not faces:
                continue

            obj = SceneHandler._find_object_by_guid(guid)
            if obj is None:
                mesh = bpy.data.meshes.new(name)
                obj = bpy.data.objects.new(name, mesh)
                obj["rhino_guid"] = guid
                target_col = SceneHandler._ensure_hierarchy(doc_name, layer_path)
                target_col.objects.link(obj)
            else:
                mesh = obj.data
                if obj.name != name:
                    obj.name = name

            obj["rhino_unit_scale"] = float(unit_scale)

            SceneHandler.populate_mesh_with_normals(
                mesh,
                verts,
                normals,
                faces,
                face_groups,
                preserve_quads=preserve_quads,
                force_face_type=force_face_type,
                is_quad_remesh=is_quad_remesh,
            )
            count += 1
        return count

    @staticmethod
    def extract_blender_objects(context, objects, subsurf_to_subd=True):
        depsgraph = context.evaluated_depsgraph_get()
        result = []
        for obj in objects:
            if obj.type != "MESH":
                continue

            has_subsurf = any(m.type == "SUBSURF" and m.show_viewport for m in obj.modifiers)
            send_as_subd = subsurf_to_subd and has_subsurf

            if send_as_subd:
                mesh = obj.data
                world_mat = obj.matrix_world
            else:
                eval_obj = obj.evaluated_get(depsgraph)
                mesh = eval_obj.to_mesh()
                world_mat = obj.matrix_world

            verts_flat = []
            for v in mesh.vertices:
                co = world_mat @ v.co
                verts_flat.extend([co.x, co.y, co.z])

            indices = []
            sizes = []
            for p in mesh.polygons:
                sizes.append(len(p.vertices))
                indices.extend(p.vertices)

            result.append(
                {
                    "name": obj.name,
                    "rhino_guid": obj.get("rhino_guid", ""),
                    "as_subd": send_as_subd,
                    "verts_b64": base64.b64encode(struct.pack(f"<{len(verts_flat)}f", *verts_flat)).decode("ascii"),
                    "indices_b64": base64.b64encode(struct.pack(f"<{len(indices)}i", *indices)).decode("ascii"),
                    "sizes_b64": base64.b64encode(struct.pack(f"<{len(sizes)}i", *sizes)).decode("ascii"),
                }
            )

            if not send_as_subd:
                eval_obj.to_mesh_clear()

        return result
