#! python 3
"""
Rhino 9 Bridge Server v1.3.3
Run inside Rhino 9 ScriptEditor (CPython 3). Run once to start, run again to stop.
Supports: PING, PULL, REFACET (NURBS_GRID & QUAD_REMESH), PUSH (Mesh / SubD).
"""

import base64
import hashlib
import json
import math
import socket
import struct
import threading

import Rhino
import Rhino.Geometry as rg
import scriptcontext as sc
import System

SERVER_VERSION = "1.3.3"
HOST = "127.0.0.1"
PORT = 19890
STICKY_KEY = "RHINO9_BRIDGE_SERVER_STATE"


def _send_packet(conn, payload: dict):
    raw = json.dumps(payload).encode("utf-8")
    conn.sendall(struct.pack(">I", len(raw)) + raw)


def _recv_exact(conn, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Client disconnected")
        buf.extend(chunk)
    return bytes(buf)


def _recv_packet(conn) -> dict:
    header = _recv_exact(conn, 4)
    length = struct.unpack(">I", header)[0]
    raw = _recv_exact(conn, length)
    return json.loads(raw.decode("utf-8"))


def _doc_unit_to_meters(doc) -> float:
    return Rhino.RhinoMath.UnitScale(doc.ModelUnitSystem, Rhino.UnitSystem.Meters)


def _build_meshing_params(quality="BALANCED", config=None, doc=None, eff_scale=None):
    mp = rg.MeshingParameters()
    if config is not None:
        if eff_scale is not None and eff_scale > 0:
            m2d = 1.0 / eff_scale
        else:
            s = _doc_unit_to_meters(doc) if doc else 1.0
            m2d = (1.0 / s) if s > 0 else 1.0
        mp.SimplePlanes = bool(config.get("simple_planes", False))
        mp.GridAspectRatio = float(config.get("grid_aspect", 1.0))
        mp.MinimumEdgeLength = float(config.get("min_edge", 0.002)) * m2d
        mp.MaximumEdgeLength = float(config.get("max_edge", 0.050)) * m2d
        mp.Tolerance = float(config.get("chord_tol", 0.005)) * m2d
        mp.GridAngle = math.radians(float(config.get("angle_tol", 15.0)))
        mp.JaggedSeams = False
        mp.RefineGrid = True
        return mp

    if quality == "FAST":
        return rg.MeshingParameters.FastRenderMesh
    elif quality == "SMOOTH":
        return rg.MeshingParameters.QualityRenderMesh
    mp.SimplePlanes = False
    mp.GridAspectRatio = 1.0
    mp.RefineGrid = True
    mp.JaggedSeams = False
    return mp


def _pack_mesh(mesh: rg.Mesh, guid_str: str, name: str, layer_path: str, face_groups=None):
    mesh.Normals.ComputeNormals()
    mesh.Compact()

    verts_flat = []
    for v in mesh.Vertices:
        verts_flat.extend([float(v.X), float(v.Y), float(v.Z)])

    norms_flat = []
    for n in mesh.Normals:
        norms_flat.extend([float(n.X), float(n.Y), float(n.Z)])

    indices = []
    sizes = []
    for f in mesh.Faces:
        if f.IsQuad:
            sizes.append(4)
            indices.extend([f.A, f.B, f.C, f.D])
        else:
            sizes.append(3)
            indices.extend([f.A, f.B, f.C])

    if face_groups is None:
        face_groups = [0] * len(sizes)

    return {
        "guid": guid_str,
        "name": name,
        "layer": layer_path,
        "verts_b64": base64.b64encode(struct.pack(f"<{len(verts_flat)}f", *verts_flat)).decode("ascii"),
        "normals_b64": base64.b64encode(struct.pack(f"<{len(norms_flat)}f", *norms_flat)).decode("ascii"),
        "indices_b64": base64.b64encode(struct.pack(f"<{len(indices)}i", *indices)).decode("ascii"),
        "sizes_b64": base64.b64encode(struct.pack(f"<{len(sizes)}i", *sizes)).decode("ascii"),
        "face_groups": face_groups,
    }


def _mesh_rhino_object(rh_obj, mp, preserve_quads=True, engine="NURBS_GRID", config=None):
    geom = rh_obj.Geometry
    doc = sc.doc
    layer = doc.Layers[rh_obj.Attributes.LayerIndex]
    layer_path = layer.FullPath if layer else ""
    name = rh_obj.Name or f"Rhino_{str(rh_obj.Id)[:8]}"
    guid_str = str(rh_obj.Id)

    brep = None
    if isinstance(geom, rg.Brep):
        brep = geom
    elif isinstance(geom, rg.Extrusion):
        brep = geom.ToBrep()
    elif isinstance(geom, rg.SubD):
        brep = geom.ToBrep(rg.SubDToBrepOptions())

    if engine == "QUAD_REMESH" and config is not None:
        qr = rg.QuadRemeshParameters()
        qr.TargetQuadCount = int(config.get("qr_target_count", 2500))
        qr.AdaptiveSize = float(config.get("qr_adaptive_size", 50.0))
        qr.AdaptiveQuadCount = True
        qr.DetectHardEdges = bool(config.get("qr_detect_hard_edges", True))
        qr.PreserveMeshArrayEdgesMode = int(config.get("qr_preserve_edges", 1))
        qr.TargetEdgeLength = 0.0

        remeshed = None
        if brep is not None:
            remeshed = rg.Mesh.QuadRemeshBrep(brep, qr)
        elif isinstance(geom, rg.Mesh):
            remeshed = geom.QuadRemesh(qr)

        if remeshed is not None:
            return _pack_mesh(remeshed, guid_str, name, layer_path)

    if brep is not None:
        face_meshes = rg.Mesh.CreateFromBrep(brep, mp)
        if not face_meshes:
            return None
        combined = rg.Mesh()
        face_groups = []
        for f_idx, fm in enumerate(face_meshes):
            if fm is None or fm.Faces.Count == 0:
                continue
            if preserve_quads:
                fm.Faces.ConvertTrianglesToQuads(1.5708, 0.5)
            face_groups.extend([f_idx] * fm.Faces.Count)
            combined.Append(fm)
        if combined.Faces.Count == 0:
            return None
        return _pack_mesh(combined, guid_str, name, layer_path, face_groups)

    if isinstance(geom, rg.Mesh):
        m = geom.DuplicateMesh()
        if preserve_quads:
            m.Faces.ConvertTrianglesToQuads(1.5708, 0.5)
        return _pack_mesh(m, guid_str, name, layer_path)

    return None


def _handle_request(req: dict) -> dict:
    doc = sc.doc
    cmd = req.get("cmd", "")
    doc_name = doc.Name or "Untitled.3dm"

    if cmd == "PING":
        return {"ok": True, "doc_name": doc_name, "server_version": SERVER_VERSION}

    cfg = req.get("config") or {}
    auto_scale = bool(req.get("auto_scale", cfg.get("auto_scale", True)))
    unit_scale = float(req.get("unit_scale", cfg.get("unit_scale", 1.0)))
    # Auto ON: convert doc units to meters first, then apply Scale multiplier (1.0 = real-world, 100 = 100x)
    # Auto OFF: apply Scale directly to raw Rhino document units
    eff_scale = (_doc_unit_to_meters(doc) * unit_scale) if auto_scale else unit_scale

    if cmd == "PULL":
        only_vis = bool(req.get("only_visible", True))
        only_sel = bool(req.get("only_selected", False))
        quality = req.get("quality", "BALANCED")
        preserve_quads = bool(req.get("preserve_quads", True))
        mp = _build_meshing_params(quality=quality, doc=doc, eff_scale=eff_scale)

        rh_objs = []
        for obj in doc.Objects:
            if only_vis and obj.IsHidden:
                continue
            if only_sel and not obj.IsSelected(False):
                continue
            rh_objs.append(obj)

        sig = hashlib.sha256(
            "|".join(f"{o.Id}:{o.RuntimeSerialNumber}" for o in rh_objs).encode("utf-8")
        ).hexdigest()
        if req.get("last_hash") and req.get("last_hash") == sig:
            return {"ok": True, "doc_name": doc_name, "unchanged": True, "doc_hash": sig}

        packed = []
        for obj in rh_objs:
            item = _mesh_rhino_object(obj, mp, preserve_quads=preserve_quads)
            if item:
                packed.append(item)

        return {
            "ok": True,
            "doc_name": doc_name,
            "doc_hash": sig,
            "effective_scale": eff_scale,
            "objects": packed,
        }

    if cmd == "REFACET":
        guids = req.get("guids", [])
        config = req.get("config", {})
        engine = config.get("engine", "NURBS_GRID")
        face_type = config.get("face_type", "QUAD")
        mp = _build_meshing_params(config=config, doc=doc, eff_scale=eff_scale)

        packed = []
        for g_str in guids:
            try:
                rh_obj = doc.Objects.FindId(System.Guid(g_str))
            except Exception:
                rh_obj = None
            if rh_obj is None:
                continue
            item = _mesh_rhino_object(
                rh_obj,
                mp,
                preserve_quads=(face_type == "QUAD"),
                engine=engine,
                config=config,
            )
            if item:
                packed.append(item)

        return {
            "ok": True,
            "doc_name": doc_name,
            "effective_scale": eff_scale,
            "objects": packed,
        }

    if cmd == "PUSH":
        m2d = (1.0 / eff_scale) if eff_scale > 0 else 1.0
        pushed = 0
        for obj_data in req.get("objects", []):
            verts_raw = base64.b64decode(obj_data["verts_b64"])
            v_flat = struct.unpack(f"<{len(verts_raw) // 4}f", verts_raw)
            idx_raw = base64.b64decode(obj_data["indices_b64"])
            indices = struct.unpack(f"<{len(idx_raw) // 4}i", idx_raw)
            sizes_raw = base64.b64decode(obj_data["sizes_b64"])
            sizes = struct.unpack(f"<{len(sizes_raw) // 4}i", sizes_raw)

            mesh = rg.Mesh()
            for i in range(0, len(v_flat), 3):
                mesh.Vertices.Add(v_flat[i] * m2d, v_flat[i + 1] * m2d, v_flat[i + 2] * m2d)

            cursor = 0
            for sz in sizes:
                if sz == 3:
                    mesh.Faces.AddFace(indices[cursor], indices[cursor + 1], indices[cursor + 2])
                elif sz == 4:
                    mesh.Faces.AddFace(
                        indices[cursor], indices[cursor + 1], indices[cursor + 2], indices[cursor + 3]
                    )
                cursor += sz
            mesh.Normals.ComputeNormals()

            attrs = Rhino.DocObjects.ObjectAttributes()
            attrs.Name = obj_data.get("name", "BlenderMesh")

            if obj_data.get("as_subd"):
                subd = rg.SubD.CreateFromMesh(mesh)
                if subd:
                    doc.Objects.AddSubD(subd, attrs)
                    pushed += 1
                    continue
            doc.Objects.AddMesh(mesh, attrs)
            pushed += 1

        doc.Views.Redraw()
        return {"ok": True, "pushed": pushed}

    return {"ok": False, "error": f"Unknown command: {cmd}"}


def _server_loop(stop_event: threading.Event):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen(4)
    srv.settimeout(0.5)
    print(f"[Rhino 9 Bridge v{SERVER_VERSION}] Listening on {HOST}:{PORT}")

    try:
        while not stop_event.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            with conn:
                try:
                    req = _recv_packet(conn)
                    resp = _handle_request(req)
                except Exception as exc:
                    resp = {"ok": False, "error": str(exc)}
                try:
                    _send_packet(conn, resp)
                except Exception:
                    pass
    finally:
        srv.close()
        print(f"[Rhino 9 Bridge v{SERVER_VERSION}] Stopped.")


def toggle_server():
    state = sc.sticky.get(STICKY_KEY)
    if state and state.get("thread") and state["thread"].is_alive():
        state["stop"].set()
        state["thread"].join(timeout=2.0)
        sc.sticky.pop(STICKY_KEY, None)
        print("[Rhino 9 Bridge] Server stopped.")
        return

    stop_event = threading.Event()
    t = threading.Thread(target=_server_loop, args=(stop_event,), daemon=True)
    t.start()
    sc.sticky[STICKY_KEY] = {"thread": t, "stop": stop_event}


if __name__ == "__main__":
    toggle_server()
