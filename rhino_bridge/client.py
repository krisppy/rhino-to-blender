import json
import socket
import struct
import time
import bpy

from . import handler

_LIVE_TIMER_INTERVAL = 1.0
_last_doc_hash = None


def _send_packet(sock, payload: dict):
    raw = json.dumps(payload).encode("utf-8")
    sock.sendall(struct.pack(">I", len(raw)) + raw)


def _recv_exact(sock, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Rhino server closed connection")
        buf.extend(chunk)
    return bytes(buf)


def _recv_packet(sock) -> dict:
    header = _recv_exact(sock, 4)
    length = struct.unpack(">I", header)[0]
    raw = _recv_exact(sock, length)
    return json.loads(raw.decode("utf-8"))


def request_rhino(payload: dict, host="127.0.0.1", port=19890, timeout=30.0) -> dict:
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        _send_packet(sock, payload)
        return _recv_packet(sock)


def ping(context) -> bool:
    wm = context.window_manager
    try:
        resp = request_rhino({"cmd": "PING"}, wm.rhino_host, wm.rhino_port, timeout=3.0)
        if resp.get("ok"):
            wm.rhino_connected = True
            wm.rhino_doc_name = resp.get("doc_name") or "Untitled.3dm"
            wm.rhino_status_msg = f"Connected ({resp.get('server_version', '1.x')})"
            return True
    except Exception as exc:
        wm.rhino_connected = False
        wm.rhino_status_msg = f"Offline: {exc}"
    return False


def pull_scene(context, check_hash=False) -> int:
    global _last_doc_hash
    wm = context.window_manager
    scene = context.scene

    req = {
        "cmd": "PULL",
        "only_visible": scene.prop_rhino_only_visible,
        "only_selected": scene.prop_rhino_only_selected,
        "quality": scene.prop_rhino_mesh_quality,
        "preserve_quads": scene.prop_rhino_preserve_quads,
        "auto_scale": scene.prop_rhino_auto_scale,
        "unit_scale": scene.prop_rhino_unit_scale,
        "last_hash": _last_doc_hash if check_hash else None,
    }
    resp = request_rhino(req, wm.rhino_host, wm.rhino_port, timeout=45.0)
    if not resp.get("ok"):
        raise RuntimeError(resp.get("error", "Unknown Rhino error"))

    wm.rhino_doc_name = resp.get("doc_name") or "Untitled.3dm"
    if resp.get("unchanged"):
        return 0

    _last_doc_hash = resp.get("doc_hash")
    objects_data = resp.get("objects", [])
    unit_scale = resp.get("effective_scale")
    if unit_scale is None:
        unit_scale = scene.prop_rhino_unit_scale

    count = handler.SceneHandler.apply_objects(
        context,
        wm.rhino_doc_name,
        objects_data,
        unit_scale=unit_scale,
        preserve_quads=scene.prop_rhino_preserve_quads,
    )
    wm.rhino_last_sync_count = count
    wm.rhino_last_sync_time = time.strftime("%H:%M:%S")
    wm.rhino_status_msg = f"Synced {count} obj(s) at {wm.rhino_last_sync_time}"
    return count


def refacet_selected(context) -> int:
    wm = context.window_manager
    scene = context.scene

    selected_guids = []
    for obj in context.selected_objects:
        guid = obj.get("rhino_guid")
        if guid:
            selected_guids.append(guid)

    if not selected_guids:
        return 0

    config = {
        "engine": scene.prop_rhino_remesh_engine,
        "face_type": scene.prop_rhino_face_type,
        "min_edge": scene.prop_rhino_min_edge,
        "max_edge": scene.prop_rhino_max_edge,
        "chord_tol": scene.prop_rhino_chord_tol,
        "angle_tol": scene.prop_rhino_angle_tol,
        "grid_aspect": scene.prop_rhino_grid_aspect,
        "simple_planes": scene.prop_rhino_simple_planes,
        "qr_target_count": scene.prop_rhino_qr_target_count,
        "qr_adaptive_size": scene.prop_rhino_qr_adaptive_size,
        "qr_detect_hard_edges": scene.prop_rhino_qr_detect_hard_edges,
        "qr_preserve_edges": int(scene.prop_rhino_qr_preserve_edges),
        "auto_scale": scene.prop_rhino_auto_scale,
        "unit_scale": scene.prop_rhino_unit_scale,
    }

    req = {
        "cmd": "REFACET",
        "guids": selected_guids,
        "auto_scale": scene.prop_rhino_auto_scale,
        "unit_scale": scene.prop_rhino_unit_scale,
        "config": config,
    }
    resp = request_rhino(req, wm.rhino_host, wm.rhino_port, timeout=120.0)
    if not resp.get("ok"):
        raise RuntimeError(resp.get("error", "Refacet failed"))

    objects_data = resp.get("objects", [])
    unit_scale = resp.get("effective_scale")
    if unit_scale is None:
        unit_scale = scene.prop_rhino_unit_scale

    face_type = scene.prop_rhino_face_type if scene.prop_rhino_remesh_engine == "NURBS_GRID" else "QUAD"

    count = handler.SceneHandler.apply_objects(
        context,
        wm.rhino_doc_name or "Untitled.3dm",
        objects_data,
        unit_scale=unit_scale,
        preserve_quads=(face_type == "QUAD"),
        force_face_type=face_type,
        is_quad_remesh=(scene.prop_rhino_remesh_engine == "QUAD_REMESH"),
    )
    wm.rhino_last_sync_time = time.strftime("%H:%M:%S")
    wm.rhino_status_msg = f"Rebuilt {count} obj(s) ({scene.prop_rhino_remesh_engine})"
    return count


def push_objects(context, objects) -> int:
    wm = context.window_manager
    scene = context.scene
    payload_objs = handler.SceneHandler.extract_blender_objects(
        context,
        objects,
        subsurf_to_subd=scene.prop_rhino_subsurf_to_subd,
    )
    if not payload_objs:
        return 0

    req = {
        "cmd": "PUSH",
        "objects": payload_objs,
        "auto_scale": scene.prop_rhino_auto_scale,
        "unit_scale": scene.prop_rhino_unit_scale,
    }
    resp = request_rhino(req, wm.rhino_host, wm.rhino_port, timeout=45.0)
    if not resp.get("ok"):
        raise RuntimeError(resp.get("error", "Push failed"))

    pushed = resp.get("pushed", len(payload_objs))
    wm.rhino_status_msg = f"Pushed {pushed} obj(s) to Rhino"
    return pushed


def _live_link_tick():
    wm = bpy.context.window_manager
    if not wm.rhino_live_link or not wm.rhino_connected:
        return None
    try:
        pull_scene(bpy.context, check_hash=True)
    except Exception:
        wm.rhino_live_link = False
        wm.rhino_connected = False
        wm.rhino_status_msg = "Live Link lost connection"
        return None
    return _LIVE_TIMER_INTERVAL


def start_live_link(context):
    wm = context.window_manager
    wm.rhino_live_link = True
    if not bpy.app.timers.is_registered(_live_link_tick):
        bpy.app.timers.register(_live_link_tick, first_interval=_LIVE_TIMER_INTERVAL)


def stop_live_link():
    if bpy.app.timers.is_registered(_live_link_tick):
        bpy.app.timers.unregister(_live_link_tick)
    if bpy.context and bpy.context.window_manager:
        bpy.context.window_manager.rhino_live_link = False
