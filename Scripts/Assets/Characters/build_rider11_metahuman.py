"""Run in CharacterQuality, UE 5.9 editor with MetaHuman Creator Core Data."""
import hashlib
import json
import os
from pathlib import Path
import sys

import unreal as ue

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Scripts/Validation"))
import review_meta_human_head as qa

RIDER = ROOT / "Assets/Characters/Rider11"
PHOTO = ROOT / "Research/Characters/Promoters/尽墨for车/01-user-promoter-portrait.png"
OPTIONAL = "/MetaHumanCharacter/Optional/"
BASE = "/Game/CharacterReview/Rider11BaseV1"
SUBSYSTEM = ue.get_editor_subsystem(ue.MetaHumanCharacterEditorSubsystem)
LIB = ue.EditorAssetLibrary


def style(character, hair):
    palette = SUBSYSTEM.get_preview_collection(character)
    instance = palette.default_instance
    for slot in ("Beard", "Mustache"):
        instance.set_single_slot_selection(slot, ue.MetaHumanPaletteItemKey())
    wardrobe = {}
    for slot, path in {
        "Hair": "Grooms/Bindings/Hair/WI_Hair_S_" + hair,
        "Eyebrows": "Grooms/Bindings/Eyebrows/WI_Eyebrows_M_Natural",
        "Eyelashes": "Grooms/Bindings/Eyelashes/WI_Eyelashes_S_Fine",
        "Outfits": "Clothing/WI_DefaultGarment",
    }.items():
        item = ue.load_asset(OPTIONAL + path)
        if not item:
            raise RuntimeError(path)
        key = palette.try_add_item_from_wardrobe_item(slot, item)
        instance.set_single_slot_selection(slot, key)
        wardrobe[slot] = key
    SUBSYSTEM.on_edit_preview_collection(character)
    SUBSYSTEM.assemble_for_preview(character=character)
    for slot, key in wardrobe.items():
        params = instance.get_instance_parameters(item_path=ue.MetaHumanPaletteItemPath(item_key=key))
        for param in params:
            name = str(param.name)
            if name == "Melanin":
                param.set_float(value=.91 if slot == "Hair" else .83)
            elif name == "Roughness":
                param.set_float(value=.51)
            elif name in ("PrimaryColorShirt", "PrimaryColorShort", "SecondaryColorShort", "SecondaryColorShirt"):
                param.set_color(value=ue.LinearColor(.018, .023, .03, 1))
    SUBSYSTEM.on_edit_preview_collection(character)
    SUBSYSTEM.assemble_for_preview(character=character)


def create_base():
    if LIB.does_asset_exist(BASE):
        return
    character = LIB.duplicate_asset(OPTIONAL + "Presets/Kelvin", BASE)
    if not character or not SUBSYSTEM.try_add_object_to_edit(character):
        raise RuntimeError("Could not open Rider11 preset copy")
    style(character, "Casual")
    if not LIB.save_loaded_asset(character, only_if_is_dirty=False):
        raise RuntimeError(BASE)
    SUBSYSTEM.remove_object_to_edit(character)


# The reference is a low-light mirror portrait. Use manually identified visible
# features, never infer a depth from this view. Pixel positions in the 1416x1875 photo.
# The baseline screen positions were measured at 800px square, 31 degree horizontal FOV.
GUIDES = [
    # control IDs, distance to centre in photo, photo y, baseline half-width and y, response
    ((22, 18), 91, 329, 64, 346, .55),       # outer canthi
    ((33, 19), 34, 332, 25, 350, .50),       # inner canthi
    ((44, 20), 60, 325, 46, 340, .65),       # upper lids
    ((53, 37), 60, 336, 46, 354, .65),       # lower lids
    ((10, 26), 65, 283, 54, 311, .60),       # brow body
    ((77, 24), 36, 287, 19, 319, .65),       # inner brows
    ((67, 45), 35, 415, 26, 410, .55),       # nostril wings
    ((48, 32), 44, 476, 36, 458, .86),       # mouth corners
    ((47, 31), 25, 465, 24, 446, .75),
    ((9, 16), 24, 488, 22, 470, .75),
]
TARGET = "/Game/CharacterReview/Rider11MetaHumanV2"


def sculpt(character):
    points = SUBSYSTEM.get_face_landmarks(character=character)
    if len(points) != 79 or abs(points[64].z-163.69) > .1:
        raise RuntimeError("Recheck Kelvin landmark numbering and camera registration")
    # Align the two pupil centres (120 reference pixels, 90 in the baseline).
    scale = 90 / 120
    edits = {}
    for pair, half, y, base_half, base_y, gain in GUIDES:
        for i in pair:
            p = points[i]
            cm_per_px = (116 - p.y) / 1442
            dx = (scale * half - base_half) * (-1 if p.x < 0 else 1)
            dz = base_y - (346 + scale * (y - 331))
            edits[i] = [round(max(-.42, min(.42, v * cm_per_px * gain)), 4) for v in (dx, 0, dz)]
    # Relax the brow arch and reduce the vertical lip opening. Hold chin and profile.
    for i, z in {51: -.12, 35: -.12, 52: -.10, 36: -.10, 5: -.16, 4: .22, 50: .08,
                 78: -.12, 25: -.12, 59: .11, 64: .13, 65: .10}.items():
        edits[i] = [0, 0, z]
    SUBSYSTEM.translate_face_landmarks(character=character, landmark_indices=list(edits),
                                       deltas=[ue.Vector(*v) for v in edits.values()])
    SUBSYSTEM.commit_face_state(character=character)
    return edits


def candidate():
    if LIB.does_asset_exist(TARGET):
        return
    character = LIB.duplicate_asset(BASE, TARGET)
    if not character or not SUBSYSTEM.try_add_object_to_edit(character):
        raise RuntimeError(TARGET)
    edits = sculpt(character)
    # Keep the original preview groom bindings on the fitted copy.
    SUBSYSTEM.assemble_for_preview(character=character)
    if not LIB.save_loaded_asset(character, only_if_is_dirty=False):
        raise RuntimeError(TARGET)
    SUBSYSTEM.remove_object_to_edit(character)
    ue.log(f"RIDER11 sculpted {len(edits)} controls")


FIT = "/Game/CharacterReview/Rider11MetaHumanV4"


def adjust_body():
    if LIB.does_asset_exist(FIT):
        return
    character = LIB.duplicate_asset(TARGET, FIT)
    if not character or not SUBSYSTEM.try_add_object_to_edit(character):
        raise RuntimeError(FIT)
    constraints = list(SUBSYSTEM.get_body_constraints(character=character))
    # The old 175.9 cm proxy is a design reference, not the subject's measured height.
    height = next(c for c in constraints if str(c.get_editor_property("name")) == "Height")
    height.set_editor_property("is_active", True)
    height.set_editor_property("target_measurement", 176.0)
    SUBSYSTEM.set_body_constraints(character, constraints)
    SUBSYSTEM.commit_body_state(character=character)
    SUBSYSTEM.assemble_for_preview(character=character)
    result = SUBSYSTEM.get_body_constraints(character=character)[0]
    ue.log(f"RIDER11 fitted {result}")
    if abs(result.get_editor_property("target_measurement") - 176.0) > .5:
        raise RuntimeError("Height constraint did not take effect")
    if not LIB.save_loaded_asset(character, only_if_is_dirty=False):
        raise RuntimeError(FIT)
    SUBSYSTEM.remove_object_to_edit(character)


def set_brow_groom(c, groom, melanin):
    palette = SUBSYSTEM.get_preview_collection(c)
    instance = palette.default_instance
    item = ue.load_asset(OPTIONAL + "Grooms/Bindings/Eyebrows/WI_Eyebrows_" + groom)
    if not item:
        raise RuntimeError(groom)
    key = palette.try_add_item_from_wardrobe_item("Eyebrows", item)
    instance.set_single_slot_selection("Eyebrows", key)
    SUBSYSTEM.on_edit_preview_collection(c)
    SUBSYSTEM.assemble_for_preview(character=c)
    path = ue.MetaHumanPaletteItemPath(item_key=key)
    values = {"Melanin": melanin, "Redness": .05, "Whiteness": 0., "Roughness": .56}
    for parameter in instance.get_instance_parameters(item_path=path):
        if str(parameter.name) in values:
            parameter.set_float(value=values[str(parameter.name)])
    SUBSYSTEM.on_edit_preview_collection(c)
    SUBSYSTEM.assemble_for_preview(character=c)


# Input offsets in centimetres. Compare evaluated landmarks after reopening the asset.
SOFT = {77: (-.16, 0, .77), 24: (.16, 0, .77), 59: (0, 0, .46),
        10: (0, 0, -.48), 26: (0, 0, -.48), 78: (.15, 0, -.13), 25: (-.15, 0, -.13)}
STRAIGHT = {77: (-.30, 0, 1.80), 24: (.30, 0, 1.80), 59: (0, 0, 1.1),
            10: (0, 0, -.10), 26: (0, 0, -.10), 78: (.15, 0, -.18), 25: (-.15, 0, -.18)}
# Lift the tail slightly. Counter the incidental outer-lid motion seen in V7.
LEVEL = {77: (-.30, 0, 1.58), 24: (.30, 0, 1.58), 59: (0, 0, .92),
         10: (0, 0, .14), 26: (0, 0, .14), 78: (.18, 0, .56), 25: (-.18, 0, .56),
         35: (0, -.05, .09), 51: (0, -.05, .09), 36: (0, -.05, .06), 52: (0, -.05, .06)}
# V9 has a hollow under its zygoma and the nasal tip hides the apertures.
MIDFACE = {
    66: (.36, -.76, .04), 23: (-.36, -.76, .04),
    58: (.16, -.12, 0), 41: (-.16, -.12, 0),
    2: (.12, .44, .10), 29: (-.12, .44, .10),
    64: (.08, -.26, .86), 65: (0, -.08, .18),
    67: (.24, -.18, .12), 45: (-.24, -.18, .12),
}
CORNER = {
    77: (-.28, 0, .52), 24: (.28, 0, .52),
    10: (-.46, 0, .18), 26: (.46, 0, .18),
    78: (.78, 0, -.37), 25: (-.78, 0, -.37),
}
# Keep the medial brow level, bring the end in and raise its break.
SHORT = {
    77: (-.83, 0, 1.04), 24: (.83, 0, 1.04), 59: (0, 0, .45),
    10: (-.22, 0, .50), 26: (.22, 0, .50),
    78: (1.63, 0, .08), 25: (-1.63, 0, .08),
}
ROTATE = {64: (0, .32, 1.52), 65: (0, -.85, -.56),
          67: (.08, .36, .4), 45: (-.08, .36, .4)}
ROUND = {66: (.02, -.36, -.06), 23: (-.02, -.36, -.06),
         2: (.2, .95, .1), 29: (-.2, .95, .1)}
# Compare the same bridge, alae and cheek with different hair distributions.
BALANCED = {
    **ROUND, 64: (0, -.08, 1.29), 65: (0, -.57, -.12),
    67: (.2, .01, .23), 45: (-.2, .01, .23),
    77: (-1.94, 0, 1.28), 24: (1.94, 0, 1.28), 59: (0, 0, .6),
    10: (-.06, 0, -.12), 26: (.06, 0, -.12),
    78: (2.02, 0, .21), 25: (-2.02, 0, .21),
}
# Match the visible aperture without bringing the entire nose up as far as V16.
APERTURE = {
    **ROUND, 64: (0, -.29, 1.62), 65: (0, -.42, .12),
    67: (.24, -.13, .29), 45: (-.24, -.13, .29),
    35: (0, -.04, .13), 51: (0, -.04, .13), 36: (0, -.03, .08), 52: (0, -.03, .08),
}
ANGULAR = {
    **APERTURE, 77: (-2.04, .15, 2.15), 24: (2.04, .15, 2.15), 59: (0, 0, 1.12),
    10: (-.14, .17, .04), 26: (.14, .17, .04),
    78: (2.40, 0, .82), 25: (-2.40, 0, .82),
}
# Lower vermilion border (4, 9, 16), with a smaller counter-motion at the lip seal.
LIP = {4: (0, -.15, .51), 9: (0, -.08, .32), 16: (0, -.08, .32),
       50: (0, 0, -.13), 49: (0, 0, -.05), 34: (0, 0, -.05)}
BROW_LINE = {77: (-.56, .12, .85), 24: (.56, .12, .85), 59: (0, 0, .26),
             10: (-.10, .2, -.5), 26: (.10, .2, -.5),
             78: (.58, 0, .03), 25: (-.58, 0, .03),
             35: (0, -.03, .09), 51: (0, -.03, .09), 36: (0, -.03, .05), 52: (0, -.03, .05)}
# Hold upper border and lip closure while reducing the central lower-lip span.
SLIM = {4: (0, -.27, .98), 9: (0, -.16, .56), 16: (0, -.16, .56),
        50: (0, .04, -.38), 49: (0, -.03, -.11), 34: (0, -.03, -.11),
        47: (0, -.02, .08), 31: (0, -.02, .08), 62: (0, -.05, -.03)}
STRAIGHT_END = {
    **SLIM, 77: (-.97, .22, 1.97), 24: (.97, .22, 1.97), 59: (0, 0, 1.1),
    10: (-.66, .2, -.99), 26: (.66, .2, -.99),
    78: (1.4, 0, .45), 25: (-1.4, 0, .45),
    35: (0, -.03, .12), 51: (0, -.03, .12), 36: (0, -.03, .06), 52: (0, -.03, .06),
}
# Source version, eyebrow groom (None keeps source), melanin, landmark edits.
VARIANTS = {
    5: (4, "M_FlatThick", .93, {}),
    6: (5, None, None, SOFT),
    7: (4, "S_FlatThin", .89, STRAIGHT),
    8: (4, "M_Full", .84, STRAIGHT),
    9: (4, "S_FlatThin", .98, LEVEL),
    10: (4, "M_Shaded", .9, LEVEL),
    11: (9, None, None, MIDFACE),
    12: (11, "M_Dense", .92, CORNER),
    13: (11, "M_Thick", .92, CORNER),
    14: (11, "M_FlatThick", .81, {**SHORT, **ROTATE, **ROUND}),
    15: (11, "M_Swept", .95, {**SHORT, **ROTATE, **ROUND}),
    16: (11, "M_Wide", .94, {**SHORT, **ROUND, 64: (0, -.41, 1.95), 65: (0, -.33, .31),
                             67: (.18, -.25, .43), 45: (-.18, -.25, .43)}),
    17: (11, "M_Wide", .73, BALANCED),
    18: (11, "M_Thick", .84, BALANCED),
    19: (11, "M_FlatThick", .68, BALANCED),
    20: (11, "M_Thick", .97, ANGULAR),
    21: (11, "M_Thick", .95, {**BALANCED, **APERTURE, 77: (-1.85, .12, 1.7),
                              24: (1.85, .12, 1.7), 78: (1.69, 0, .48), 25: (-1.69, 0, .48)}),
    # One more pass after the nonlinear solve. Keep the outer line and lift the inner third.
    22: (20, None, None, {77: (-.73, .1, .96), 24: (.73, .1, .96), 59: (0, 0, .56),
                          10: (-.49, .06, -.16), 26: (.49, .06, -.16),
                          78: (.27, 0, -.08), 25: (-.27, 0, -.08),
                          35: (0, -.02, .06), 51: (0, -.02, .06), 36: (0, -.02, .03), 52: (0, -.02, .03)}),
    23: (22, None, None, LIP),
    24: (22, None, None, {**BROW_LINE, **{i: tuple(x * 1.6 for x in v) for i, v in LIP.items()}}),
    25: (22, "M_FlatThick", .83, {**BROW_LINE, **LIP}),
    26: (22, "M_SlightArch", .97, STRAIGHT_END),
    27: (22, "M_Messy", .93, STRAIGHT_END),
    28: (22, "S_Shaded", .98, STRAIGHT_END),
    # Shift emphasis away from the medial tuft and towards the outer third.
    29: (22, "M_Messy", 1., {**STRAIGHT_END, 77: (-1.25, .06, .34), 24: (1.25, .06, .34),
                             59: (0, 0, .15), 10: (-.75, .23, -.65), 26: (.75, .23, -.65),
                             78: (1.38, 0, 1.38), 25: (-1.38, 0, 1.38)}),
}
BATCHES = {"brows": (4, 5, 6), "straight": (7, 8), "level": (9, 10), "brow_review": (4, 9),
           "midface": (11, 12, 13), "rotate": (14, 15, 16), "balanced": (17, 18, 19),
           "angular": (20, 21), "face_review": (9, 20, 22), "lip_shape": (23, 24, 25),
           "lip_line": (26, 27, 28), "lip_review": (22, 27, 29)}


def face_candidate(version):
    dest = f"/Game/CharacterReview/Rider11MetaHumanV{version}"
    entry = {"label": f"v{version}", "asset": dest}
    if LIB.does_asset_exist(dest):
        return entry
    if version == 4:
        raise RuntimeError(f"Missing fitted source: {FIT}")
    source, groom, melanin, edits = VARIANTS[version]
    c = LIB.duplicate_asset(face_candidate(source)["asset"], dest)
    if not c or not SUBSYSTEM.try_add_object_to_edit(c):
        raise RuntimeError(dest)
    try:
        if edits:
            points = SUBSYSTEM.get_face_landmarks(character=c)
            expected = {4: 166.84, 5: 166.84, 9: 167.31, 11: 167.31, 20: 167.54, 22: 167.55}[source]
            if len(points) != 79 or abs(points[24].z - expected) > .15:
                raise RuntimeError("Recheck source landmarks before applying offsets")
            SUBSYSTEM.translate_face_landmarks(character=c, landmark_indices=list(edits),
                                               deltas=[ue.Vector(*v) for v in edits.values()])
            SUBSYSTEM.commit_face_state(character=c)
        if groom:
            set_brow_groom(c, groom, melanin)
        else:
            SUBSYSTEM.assemble_for_preview(character=c)
        if not LIB.save_loaded_asset(c, only_if_is_dirty=False):
            raise RuntimeError(dest)
    finally:
        SUBSYSTEM.remove_object_to_edit(c)
    return entry


class RiderReview(qa.Review):
    def open_asset(self, entry):
        super().open_asset(entry)
        controls = SUBSYSTEM.get_body_constraints(character=self.character)
        height = next(c for c in controls if str(c.get_editor_property("name")) == "Height")
        data = self.report["assets"][entry["label"]]
        data["height_setting_cm"] = float(height.get_editor_property("target_measurement"))
        data["height_constrained"] = bool(height.get_editor_property("is_active"))
        if "alae" in self.job["regions"]:
            # Geometry in the editor's XYZ frame, independent of the preview lighting.
            p = data["points"]
            data["midface_mm"] = {
                "tip_above_mean_ala": round(10 * (p[64][2] - (p[67][2] + p[45][2]) / 2), 3),
                "tip_forward_of_base": round(10 * (p[64][1] - p[65][1]), 3),
                "ala_span": round(10 * (p[45][0] - p[67][0]), 3),
                "cheek_forward_of_lower_cheek": round(5 * (p[66][1] + p[23][1] - p[2][1] - p[29][1]), 3),
            }
        if "lower_lip" in self.job["regions"]:
            p = data["points"]
            data["lower_lip_spans_mm"] = [round(10 * (p[a][2] - p[b][2]), 3)
                                          for a, b in ((49, 9), (50, 4), (34, 16))]
        if not data["assembly_ready"]:
            SUBSYSTEM.can_build_meta_human(character=self.character, log_error=True)


def run():
    create_base()
    phase = os.environ.get("RIDGE_RIDER_PHASE", "review")
    items = [{"label": "baseline", "asset": BASE}]
    if phase != "baseline":
        candidate()
        items.append({"label": "rider11", "asset": TARGET})
    if phase in ("fit", "compare") or phase in BATCHES:
        adjust_body()
        items.append({"label": "fit", "asset": FIT})
    if phase in ("single", "body", "fit"):
        items = items[-1:]
    if phase in BATCHES:
        items = [face_candidate(v) for v in BATCHES[phase]]
    settings = {
        "studio": "/Game/CharacterReview/ReviewStudio", "image_size": 2160, "landmark_count": 79,
        "regions": {"brow": [10, 24, 26, 59, 77], "nose_tip": [64],
                    "eyelids": [19, 20, 33, 35, 36, 37, 44, 51, 52, 53],
                    "mouth": [4, 5, 9, 16, 31, 32, 47, 48, 49, 50], "chin": [62]},
        "assets": items, "photo_sha256": hashlib.sha256(PHOTO.read_bytes()).hexdigest(),
    }
    if phase in BATCHES:
        settings["regions"].update(inner=[77, 24], arch=[10, 26], tail=[78, 25])
        settings.update(image_size=3840, image_height=2160, views=[
            ("front", 1, 90, 108, 165), ("quarter", 1, 53, 108, 165)])
    if phase in ("midface", "rotate", "balanced", "angular", "face_review"):
        settings["regions"].update(cheek=[66, 23], lateral=[58, 41], lower_cheek=[2, 29],
                                   alae=[67, 45], subnasale=[65])
    if phase in ("lip_shape", "lip_line", "lip_review"):
        settings["regions"].update(lower_lip=[4, 9, 16], upper_lip=[5, 31, 47], seal=[50, 49, 34],
                                   corners=[32, 48], cheek=[66, 23], alae=[67, 45], subnasale=[65])
    if phase in ("brow_review", "face_review", "lip_review"):
        settings["displacement_limits_mm"] = {"eyelids": 1., "chin": .1}
        if phase == "lip_review":
            settings["displacement_limits_mm"].update(upper_lip=.6, corners=.4, nose_tip=.1,
                                                      cheek=.1, alae=.1, chin=.6)
        else:
            settings["displacement_limits_mm"]["mouth"] = .1
        if phase == "brow_review":
            settings["displacement_limits_mm"]["nose_tip"] = .1
        settings["views"] = [(label, pitch, yaw, 116 if pitch > 1 else 108, 166 if pitch > 1 else 165)
                             for label, pitch, yaw, _, _ in qa.VIEWS]
    if phase in ("face_review", "lip_review"):
        settings["views"].append(("low-angle", -12, 90, 108, 164))
    if phase in ("body", "fit"):
        center = 165 if phase == "fit" else 169
        angles = [90, 45, 0, -45, -90, -135, 180, 135]
        settings.update(image_size=3840, image_height=2160, views=[
            (f"body-{i * 45:03d}", 0, angle, 685, 90) for i, angle in enumerate(angles)
        ] + [("close-front", 1, 90, 108, center), ("close-quarter", 1, 53, 108, center)])
    review = RiderReview(settings)
    # Keep the same lighting and exposure for both candidates.
    for actor in review.actors.get_all_level_actors():
        if actor.get_actor_label() in ("Key", "Fill", "Front", "Outline"):
            light = actor.get_component_by_class(ue.DirectionalLightComponent)
            if light:
                light.set_editor_property("intensity", light.get_editor_property("intensity") * .38)
    ue.SystemLibrary.execute_console_command(review.editor.get_editor_world(), "r.ExposureOffset -1.6")
    review.report.update(exposure_offset=-1.6, light_multiplier=.38)
    review.deadline += 420  # Cold texture and groom caches can take several minutes.
    review.run()


run()
