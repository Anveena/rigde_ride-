"""Run in the MetaHuman review project with -ExecutePythonScript and RIDGE_HEAD_REVIEW_JOB."""

import json
import math
import os
from pathlib import Path
import shutil
import struct
import time
import traceback
from datetime import datetime, timezone

import unreal as ue


VIEWS = (
    ("front", 1, 90, 116, 164),
    ("left-quarter", 1, 53, 116, 164),
    ("left-profile", 1, 2, 116, 164),
    ("rear", 1, -90, 116, 164),
    ("right-profile", 1, 178, 116, 164),
    ("right-quarter", 1, 145, 116, 164),
    ("high-angle", 42, 90, 116, 167),
)


def position_and_rotation(pitch, yaw, distance, center):
    p, y = math.radians(pitch), math.radians(yaw)
    position = center + ue.Vector(distance * math.cos(p) * math.cos(y),
        distance * math.cos(p) * math.sin(y), distance * math.sin(p))
    return position, ue.MathLibrary.find_look_at_rotation(position, center)


def geometry_report(component, mh):
    mesh = component.get_skinned_asset()
    if not mesh:
        raise RuntimeError(f"No skeletal mesh in {component.get_name()}")
    vertices, indices, *_ = mh.get_mesh_data_for_conforming(mesh)
    if not vertices or not indices or len(indices) % 3 or min(indices) < 0 or max(indices) >= len(vertices):
        raise RuntimeError(f"Invalid mesh topology in {component.get_name()}")
    channels = [(p.x, p.y, p.z) for p in vertices]
    if any(not all(map(math.isfinite, point)) for point in channels):
        raise RuntimeError(f"Non-finite vertex coordinate in {component.get_name()}")
    slots = [component.get_material(index) for index in range(component.get_num_materials())]
    if not slots or any(material is None for material in slots):
        raise RuntimeError(f"Missing material assignment in {component.get_name()}")
    extents = list(zip(*channels))
    return {"vertices": len(vertices), "triangles": len(indices) // 3, "material_slots": len(slots),
        "bounds_cm": [[min(axis), max(axis)] for axis in extents]}


def screenshot_size(path):
    with path.open("rb") as source:
        header = source.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"Missing or invalid PNG: {path}")
    return struct.unpack(">II", header[16:24])


class Review:
    def __init__(self, job):
        self.job = job
        self.mh = ue.get_editor_subsystem(ue.MetaHumanCharacterEditorSubsystem)
        self.actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
        self.editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
        self.assets = ue.EditorAssetLibrary
        self.project = Path(ue.Paths.project_dir()).resolve()
        self.run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.output = self.project / "Saved" / "RiderReview" / self.run_id
        self.output.mkdir(parents=True)
        self.size = int(job.get("image_size", 2160))
        self.height = int(job.get("image_height", self.size))
        self.views = job.get("views", VIEWS)
        self.report = {"run": self.run_id, "input": job, "units": "cm", "resolution": [self.size, self.height],
            "views": [list(view) for view in self.views], "assets": {}, "status": "running"}
        self.label_index = 0
        self.view_index = 0
        self.warming_groom = False
        self.character = self.actor = self.capture = None
        self.not_before = time.monotonic()
        self.deadline = self.not_before + 230

        level = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
        if not level.load_level(job["studio"]):
            raise RuntimeError("Cannot load the designated review studio")

        for name, pitch, yaw, strength, rgb in (
            ("Key", 30, 52, 5.0, (255, 248, 238)),
            ("Fill", 23, 147, 3.0, (221, 234, 255)),
            ("Front", 5, 92, 1.0, (255, 250, 245)),
            ("Outline", 24, -85, 3.0, (234, 242, 255)),
        ):
            point, rotation = position_and_rotation(pitch, yaw, 350, ue.Vector(0, 0, 158))
            light = self.actors.spawn_actor_from_class(ue.DirectionalLight, point, rotation)
            light.set_actor_label(name)
            component = light.get_component_by_class(ue.DirectionalLightComponent)
            component.set_editor_property("intensity", strength)
            component.set_editor_property("light_color", ue.Color(*rgb))

        self.camera = self.actors.spawn_actor_from_class(ue.CameraActor, ue.Vector(), ue.Rotator())
        self.camera.camera_component.set_field_of_view(31)
        self.camera.camera_component.set_editor_property("aspect_ratio", self.size / self.height)

    def open_asset(self, entry):
        created = not self.assets.does_asset_exist(entry["asset"])
        if created:
            self.character = self.assets.duplicate_asset(entry["derive_from"], entry["asset"])
        else:
            self.character = ue.load_asset(entry["asset"])
        if not self.character or not self.mh.try_add_object_to_edit(self.character):
            raise RuntimeError(f"Unable to open {entry['asset']}")

        points = self.mh.get_face_landmarks(character=self.character)
        if len(points) != self.job["landmark_count"]:
            raise RuntimeError("Face landmark topology does not match the review configuration")
        if created:
            edits = entry.get("control_deltas_cm", {})
            if edits:
                self.mh.translate_face_landmarks(character=self.character,
                    landmark_indices=[int(i) for i in edits], deltas=[ue.Vector(*value) for value in edits.values()])
                self.mh.commit_face_state(character=self.character)
            if "hair" in entry:
                collection = self.mh.get_preview_collection(self.character)
                instance = collection.default_instance
                hair = ue.load_asset(entry["hair"])
                if not hair:
                    raise RuntimeError(f"Could not load {entry['hair']}")
                key = collection.try_add_item_from_wardrobe_item("Hair", hair)
                instance.set_single_slot_selection("Hair", key)
                self.mh.on_edit_preview_collection(self.character)
                self.mh.assemble_for_preview(character=self.character)
                for parameter in instance.get_instance_parameters(item_path=ue.MetaHumanPaletteItemPath(item_key=key)):
                    if str(parameter.name) in ("Melanin", "Roughness"):
                        parameter.set_float(value=.83 if str(parameter.name) == "Melanin" else .53)
                self.mh.on_edit_preview_collection(self.character)

        self.mh.assemble_for_preview(character=self.character)
        points = [[p.x, p.y, p.z] for p in self.mh.get_face_landmarks(character=self.character)]
        if any(not all(map(math.isfinite, point)) for point in points):
            raise RuntimeError("Face landmarks contain a non-finite coordinate")
        self.actor = self.mh.spawn_meta_human_actor(character=self.character)
        if not self.actor:
            raise RuntimeError("The character preview actor could not be spawned")
        meshes = {c.get_name(): geometry_report(c, self.mh)
            for c in self.actor.get_components_by_class(ue.SkeletalMeshComponent)}
        if not {"Body", "Face"}.issubset(meshes):
            raise RuntimeError("The review actor did not have both face and body meshes")
        self.report["assets"][entry["label"]] = {"asset": entry["asset"], "points": points, "meshes": meshes,
            "has_high_resolution_textures": self.character.has_high_resolution_textures,
            "assembly_ready": self.mh.can_build_meta_human(character=self.character, log_error=False), "images": {}}
        if created:
            self.assets.save_loaded_asset(self.character)
        self.actor.set_actor_location(ue.Vector(), False, False)
        self.frame_view(self.views[0])
        self.warming_groom = True
        self.not_before = time.monotonic() + 12

    def frame_view(self, view):
        _, pitch, yaw, distance, center_z = view
        point, rotation = position_and_rotation(pitch, yaw, distance, ue.Vector(0, 0, center_z))
        self.camera.set_actor_location_and_rotation(point, rotation, False, False)
        self.editor.set_level_viewport_camera_info(point, rotation)

    def tick(self, _delta):
        try:
            self.advance()
        except Exception:
            self.finish("failed", traceback.format_exc())

    def advance(self):
        now = time.monotonic()
        if now > self.deadline:
            raise RuntimeError("Timed out waiting for the review renders")
        if now < self.not_before:
            return
        entries = self.job["assets"]
        if self.label_index == len(entries):
            self.finish("complete")
            return
        entry = entries[self.label_index]
        if not self.actor:
            self.open_asset(entry)
            return

        if self.capture is not None:
            if not self.capture.is_task_done():
                return
            path = self.project / "Saved" / "Screenshots" / "WindowsEditor" / self.filename
            if not path.is_file() or screenshot_size(path) != (self.size, self.height):
                raise RuntimeError(f"Screenshot missing or wrong dimensions: {path}")
            self.capture = None
            if self.warming_groom:
                # The first high-resolution render can omit strands while the groom initializes.
                self.warming_groom = False
                self.not_before = now + 2
                return
            view = self.views[self.view_index][0]
            destination = self.output / f"{entry['label']}-{view}.png"
            shutil.copyfile(path, destination)
            self.report["assets"][entry["label"]]["images"][view] = destination.name
            self.view_index += 1

        if self.view_index == len(self.views):
            self.mh.remove_object_to_edit(self.character)
            self.actor = self.character = None
            self.label_index += 1
            self.view_index = 0
            return

        view = self.views[self.view_index][0]
        self.frame_view(self.views[self.view_index])
        suffix = "-warmup" if self.warming_groom else ""
        self.filename = f"HeadReview-{self.run_id}-{entry['label']}-{view}{suffix}.png"
        self.capture = ue.AutomationLibrary.take_high_res_screenshot(self.size, self.height, self.filename,
            self.camera, delay=.5)
        if not self.capture:
            raise RuntimeError(f"Could not request capture for {entry['label']} / {view}")
        self.not_before = now + 1.5

    def finish(self, status, error=None):
        self.report["status"] = status
        if error:
            self.report["error"] = error
            ue.log_error(error)
        else:
            baseline = next(iter(self.report["assets"].values()))
            for asset in self.report["assets"].values():
                points = asset["points"]
                asset["change_from_baseline"] = {
                    name: {"max_displacement_mm": round(10 * max(math.dist(points[i], baseline["points"][i]) for i in indices), 3),
                        "mean_forward_change_mm": round(10 * sum(points[i][1] - baseline["points"][i][1] for i in indices) / len(indices), 3)}
                    for name, indices in self.job["regions"].items()}
                asset["review_flags"] = [f"{name}: exceeds {limit} mm displacement"
                    for name, limit in self.job.get("displacement_limits_mm", {}).items()
                    if asset["change_from_baseline"][name]["max_displacement_mm"] > limit]
                for name, mesh in asset["meshes"].items():
                    source_mesh = baseline["meshes"].get(name, {})
                    if any(mesh[key] != source_mesh.get(key) for key in ("vertices", "triangles", "material_slots")):
                        asset["review_flags"].append(f"{name}: mesh or material counts changed")
        (self.output / "report.json").write_text(json.dumps(self.report, indent=2), encoding="utf-8")
        ue.log(f"RIDER_QA {status}: {self.output}")
        ue.unregister_slate_post_tick_callback(self.handle)
        ue.EditorPythonScripting.set_keep_python_script_alive(False)

    def run(self):
        ue.EditorPythonScripting.set_keep_python_script_alive(True)
        self.handle = ue.register_slate_post_tick_callback(self.tick)


if __name__ == "__main__":
    job = json.loads(Path(os.environ["RIDGE_HEAD_REVIEW_JOB"]).read_text(encoding="utf-8-sig"))
    Review(job).run()
