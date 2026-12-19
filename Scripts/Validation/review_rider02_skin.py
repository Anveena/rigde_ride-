"""Read-only 4K skin checks for existing Rider02 preview assets, UE 5.9."""
import json
import os
from pathlib import Path
import sys
import time
import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Assets/Characters"))
import build_rider02_metahuman as rider


def face_textures(face):
    result = {}
    for slot in range(face.get_num_materials()):
        mat = face.get_material(slot)
        if not mat:
            continue
        try:
            names = ue.MaterialEditingLibrary.get_texture_parameter_names(mat)
            for param in names:
                tex = mat.get_texture_parameter_value(param)
                if isinstance(tex, ue.Texture2D):
                    key = f"{slot}/{param}"
                    result[key] = [tex.get_name(), int(tex.blueprint_get_size_x()), int(tex.blueprint_get_size_y())]
        except Exception as exc:
            ue.log_warning(f"SKIN slot {slot} {mat.get_name()} {exc}")
    return result


class SkinReview(rider.RiderReview):
    def frame_view(self, view):
        super().frame_view(view)
        label = self.job["assets"][self.label_index]["label"]
        data = self.report["assets"][label]
        face = next(c for c in self.actor.get_components_by_class(ue.SkeletalMeshComponent) if c.get_name() == "Face")
        world = self.editor.get_editor_world()
        if view[0] == "resident" and "textures" not in data:
            data["textures"] = face_textures(face)
            if not data["textures"]:
                raise RuntimeError("Missing face texture audit")
            (self.output / "face-textures.json").write_text(json.dumps(data["textures"], indent=2), encoding="utf-8")
            ue.log(f"SKIN {label} textures {len(data['textures'])}")
            ue.SystemLibrary.execute_console_command(world, "r.Streaming.PoolSize 3000")
            face.set_editor_property("force_mip_streaming", True)
            self.settle_until = time.monotonic() + 5

    def advance(self):
        # Wait for streaming before measuring the second resident frame.
        if time.monotonic() >= getattr(self, "settle_until", 0):
            super().advance()


def run():
    label = os.environ.get("RIDGE_SKIN_VERSION", "v17")
    if not label.startswith("v") or not label[1:].isdigit():
        raise ValueError(label)
    path = rider.PREFIX + label.upper()
    if not rider.LIB.does_asset_exist(path):
        raise ValueError(path)
    settings = {
        "studio": "/Game/CharacterReview/ReviewStudio", "image_size": 3840, "image_height": 2160,
        "counts": {label: 125}, "landmark_count": 125, "phase": "studio",
        "assets": [{"label": label, "asset": path}],
        "regions": {}, "views": [(name, 1, 90, 120, 0) for name in
                                   ("front", "repeat", "resident", "resident-repeat")] +
                                  [("left-quarter", 1, 53, 120, 0), ("right-quarter", 1, 145, 120, 0)],
    }
    review = SkinReview(settings)
    rider.portrait_lights(review)
    ue.SystemLibrary.execute_console_command(review.editor.get_editor_world(), "r.ExposureOffset -1.85")
    review.report.update(exposure_offset=-1.85, check="skin", requested_pool_mb=[1000, 3000])
    ue.SystemLibrary.execute_console_command(review.editor.get_editor_world(), "r.Streaming.PoolSize 1000")
    review.deadline += 300
    review.run()


if __name__ == "__main__":
    run()
