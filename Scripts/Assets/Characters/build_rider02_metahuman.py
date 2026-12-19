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

RIDER = ROOT / "Assets/Characters/Rider02"
REF = ROOT / "Research/Characters/Bikes/Jackson Goldstone"
OPTIONAL = "/MetaHumanCharacter/Optional/"
PREFIX = "/Game/CharacterReview/Rider02"
SUBSYSTEM = ue.get_editor_subsystem(ue.MetaHumanCharacterEditorSubsystem)
LIB = ue.EditorAssetLibrary


def style(character, hair, brow="M_Thick", melanin=.55, brow_melanin=.74):
    palette = SUBSYSTEM.get_preview_collection(character)
    instance = palette.default_instance
    for slot in ("Beard", "Mustache"):
        instance.set_single_slot_selection(slot, ue.MetaHumanPaletteItemKey())
    wardrobe = {}
    for slot, path in {
        "Hair": "Grooms/Bindings/Hair/WI_Hair_" + hair,
        "Eyebrows": "Grooms/Bindings/Eyebrows/WI_Eyebrows_" + brow,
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
                param.set_float(value=melanin if slot == "Hair" else brow_melanin if slot == "Eyebrows" else .74)
            elif name == "Redness":
                param.set_float(value=.21 if slot == "Hair" else .11)
            elif name == "Roughness":
                param.set_float(value=.51)
            elif name in ("PrimaryColorShirt", "PrimaryColorShort", "SecondaryColorShort", "SecondaryColorShirt"):
                param.set_color(value=ue.LinearColor(.28, .009, .008, 1) if name == "PrimaryColorShirt" else ue.LinearColor(.012, .016, .02, 1))
    SUBSYSTEM.on_edit_preview_collection(character)
    SUBSYSTEM.assemble_for_preview(character=character)


PRESETS = {"baseA": ("Orlando", "M_Layered"), "baseB": ("Mateo", "S_BobLayered")}
# Orlando uses 125 controls, distinct from the 85-point Mateo comparison.
# Offsets in cm. Use the cap-free headshot for proportions and the portrait
# for the brow, cheek contour and hair colour. Do not bake in an open mouth.
FIT = {
    1: (1.1, 0, .42), 27: (-1.1, 0, .42), 2: (.76, 0, .16), 28: (-.76, 0, .16),
    61: (.74, -.16, .16), 41: (-.74, -.16, .16), 60: (0, -.12, .48),
    119: (.26, 0, .14), 120: (-.26, 0, .14),
    22: (0, .25, .23), 64: (0, .25, .23), 10: (0, .38, .22), 16: (0, .38, .22),
    75: (0, .05, .73), 23: (0, .05, .73), 57: (0, 0, .42),
    9: (.12, 0, .13), 25: (-.12, 0, .13), 24: (-.45, 0, -.14), 76: (.45, 0, -.14),
    42: (.04, 0, .10), 19: (-.04, 0, .10), 51: (0, .03, -.06), 35: (0, .03, -.06),
    21: (-.28, 0, .15), 17: (.28, 0, .15), 31: (.13, 0, 0), 18: (-.13, 0, 0),
    62: (.12, -.36, .68), 63: (0, -.14, .27), 43: (-.09, .05, .15), 65: (.09, .05, .15),
    46: (-.56, .12, 1.13), 30: (.56, .12, 1.13), 45: (-.11, 0, .31), 29: (.11, 0, .31),
    8: (-.08, 0, .25), 15: (.08, 0, .25), 48: (0, .04, .35), 4: (0, .1, .21),
    3: (0, 0, .08), 47: (-.1, 0, .34), 32: (.1, 0, .34),
    83: (1.1, 0, 0), 82: (-1.1, 0, 0), 81: (.85, 0, 0), 80: (-.85, 0, 0),
}
# Design dimensions for the static sample, not measurements of the athlete.
BODY = {"Height": 178., "Neck": 35.8, "Neck Base": 38., "Chest": 94., "Waist": 75., "Hip": 94.}
SOFT = {
    1: (1.32, 0, .26), 27: (-1.32, 0, .26), 2: (1.05, .34, .26), 28: (-1.05, .34, .26),
    61: (.45, 0, .22), 41: (-.45, 0, .22), 60: (0, -.21, .53),
    22: (.05, .26, .35), 64: (-.05, .26, .35), 10: (.01, .37, .26), 16: (-.01, .37, .26),
    46: (-.68, .24, 1.68), 30: (.68, .24, 1.68),
    45: (-.14, 0, .45), 29: (.14, 0, .45), 8: (-.08, .08, .32), 15: (.08, .08, .32),
    48: (0, 0, .31), 4: (0, .08, .34), 3: (0, 0, .10), 47: (0, 0, .48), 32: (0, 0, .48),
    62: (.08, -.4, .76), 63: (0, 0, .23), 65: (.1, 0, .15), 43: (-.1, 0, .15),
    75: (-.22, 0, .66), 23: (.22, 0, .66), 57: (0, 0, .24),
    9: (.08, 0, .21), 25: (-.08, 0, .21), 76: (.42, 0, .12), 24: (-.42, 0, .12),
    21: (-.17, 0, .12), 17: (.17, 0, .12), 51: (0, .06, .15), 35: (0, .06, .15),
}


def adjust_body(c, targets):
    constraints = list(SUBSYSTEM.get_body_constraints(character=c))
    for item in constraints:
        name = str(item.get_editor_property("name"))
        if name in targets:
            item.set_editor_property("is_active", True)
            item.set_editor_property("target_measurement", targets[name])
    SUBSYSTEM.set_body_constraints(c, constraints)
    SUBSYSTEM.commit_body_state(character=c)


FINISH = {
    83: (1.7, .16, 0), 82: (-1.7, .16, 0), 81: (1.1, 0, 0), 80: (-1.1, 0, 0),
    1: (.72, 0, .4), 27: (-.72, 0, .4), 2: (.61, .47, .1), 28: (-.61, .47, .1),
    61: (1.21, .12, .25), 41: (-1.21, .12, .25), 119: (.66, .06, .15), 120: (-.66, .06, .15),
    60: (0, -.12, .42), 52: (.85, .25, 0), 36: (-.85, .25, 0), 54: (.52, 0, 0), 37: (-.52, 0, 0),
    22: (-.05, .25, .22), 64: (.05, .25, .22), 10: (0, .53, .22), 16: (0, .53, .22),
    75: (-.10, 0, .31), 23: (.10, 0, .31), 57: (0, 0, .17),
    9: (.2, .04, -.10), 25: (-.2, .04, -.10), 76: (.44, 0, .18), 24: (-.44, 0, .18),
    35: (0, .05, .22), 51: (0, .05, .22), 19: (0, 0, .06), 42: (0, 0, .06),
    62: (.12, -.42, .74), 63: (0, -.12, .13), 65: (.11, 0, .13), 43: (-.11, 0, .13),
    46: (-.04, 0, .71), 30: (.04, 0, .71), 45: (0, .1, .23), 29: (0, .1, .23),
    4: (0, .13, .25), 48: (0, .07, .1), 47: (0, 0, .14), 32: (0, 0, .14),
}
DETAIL = {
    1: (.75, 0, .2), 27: (-.75, 0, .2), 61: (1.22, .15, .24), 41: (-1.22, .15, .24),
    119: (.83, .03, .1), 120: (-.83, .03, .1), 60: (0, -.17, .37),
    52: (1.26, -.18, -.24), 36: (-1.26, -.18, -.24), 54: (.83, 0, -.18), 37: (-.83, 0, -.18),
    22: (-.44, .91, .44), 64: (.44, .91, .44), 10: (-.22, .63, .32), 16: (.22, .63, .32),
    19: (0, 0, .29), 42: (0, 0, .29), 33: (0, .08, .13), 49: (0, .08, .13),
    35: (0, .13, -.09), 51: (0, .13, -.09), 75: (0, 0, .3), 23: (0, 0, .3),
    9: (0, 0, .32), 25: (0, 0, .32), 24: (-.23, 0, .24), 76: (.23, 0, .24),
    62: (.03, -.52, .87), 63: (0, -.32, .27), 43: (-.31, 0, .28), 65: (.31, 0, .28),
    46: (-.22, .03, .55), 30: (.22, .03, .55), 3: (0, -.18, .57), 4: (0, .11, .22),
    48: (0, -.06, .05), 8: (0, -.06, .28), 15: (0, -.06, .28),
}


def tune_surface(character, alternate):
    settings = character.get_editor_property("skin_settings").copy()
    skin = settings.get_editor_property("skin")
    skin.set_editor_property("roughness", 1.105 if alternate else 1.14)
    if alternate:
        base = ue.load_asset(OPTIONAL + "Presets/Bo").get_editor_property("skin_settings")
        skin.set_editor_property("face_texture_index", base.skin.face_texture_index)
        skin.set_editor_property("u", .31)
        skin.set_editor_property("v", .38)
    freckles = settings.get_editor_property("freckles")
    masks = ue.MetaHumanCharacterFrecklesMask
    freckles.set_editor_property("mask", next(getattr(masks, n) for n in dir(masks) if n.replace("_", "").upper() == "TYPE1"))
    freckles.set_editor_property("density", .38)
    freckles.set_editor_property("strength", .16 if alternate else .12)
    freckles.set_editor_property("saturation", .48)
    for area, values in {
        "cheeks": (.57, .49, .54), "nose": (.56, .48, .52), "under_eye": (.5, .45, .57),
        "lips": (.53, .54, .52), "forehead": (.5, .47, .52), "ears": (.55, .5, .51),
    }.items():
        region = settings.get_editor_property("accents").get_editor_property(area)
        for key, value in zip(("redness", "saturation", "lightness"), values):
            region.set_editor_property(key, value)
    SUBSYSTEM.commit_skin_settings(character, settings)
    eyes = character.get_editor_property("eyes_settings").copy()
    for side in ("eye_left", "eye_right"):
        eye = eyes.get_editor_property(side)
        eye.get_editor_property("iris").set_editor_property("global_tint", ue.LinearColor(.68, .72, .74, 1))
        eye.get_editor_property("pupil").set_editor_property("dilation", 1.07)
    SUBSYSTEM.commit_eyes_settings(character, eyes)


# Close-lipped UCI portrait. Keep the nasolabial crease outside the lip corners.
PORTRAIT = {
    83: (1.0, .06, 0), 82: (-1.0, .06, 0), 81: (.68, 0, 0), 80: (-.68, 0, 0),
    1: (1.05, .2, .7), 27: (-1.05, .2, .7), 2: (.32, .85, .35), 28: (-.32, .85, .35),
    61: (1.54, .26, .52), 41: (-1.54, .26, .52), 119: (1.33, .12, .28), 120: (-1.33, .12, .28),
    60: (0, -.31, .43), 22: (-.44, 1.16, .54), 64: (.44, 1.16, .54),
    10: (-.48, .86, .63), 16: (.48, .86, .63), 46: (-.38, -.23, 1.45), 30: (.38, -.23, 1.19),
    45: (-.1, .04, .6), 29: (.1, .04, .58), 47: (0, 0, .62), 32: (0, 0, .56),
    8: (0, .04, .72), 15: (0, .04, .65), 4: (0, -.04, .41), 48: (0, 0, .4), 3: (0, -.18, .95),
    62: (.24, -.61, 1.12), 63: (.12, -.14, .5), 43: (.04, 0, .34), 65: (.14, 0, .34),
    75: (-.2, -.14, .68), 23: (.2, -.14, .68), 57: (0, -.37, .52),
    9: (.26, -.27, .06), 25: (-.26, -.27, .06), 76: (.65, -.18, .25), 24: (-.65, -.18, .25),
    35: (0, .32, .52), 51: (0, .32, .52), 19: (0, .23, .12), 42: (0, .23, .12),
    21: (-.26, .22, -.2), 17: (.26, .22, -.2),
    52: (.97, -.22, -.52), 36: (-.97, -.22, -.52), 54: (.66, 0, -.35), 37: (-.66, 0, -.35),
}


REFINE = {
    1: (.42, 0, .23), 27: (-.42, 0, .23), 61: (.93, .08, .32), 41: (-.93, .08, .32),
    119: (.86, .22, .16), 120: (-.86, .22, .16), 60: (0, .12, .14),
    22: (-.62, .08, .14), 64: (.62, .08, .14), 10: (-.22, .32, .39), 16: (.22, .32, .39),
    46: (.24, -.17, .42), 30: (-.24, -.17, .48), 4: (0, .07, .12), 3: (0, -.05, .54),
    8: (0, 0, .28), 15: (0, 0, .24), 48: (0, .04, .24), 47: (0, 0, .22), 32: (0, 0, .24),
    62: (.03, -.31, 1.35), 63: (.06, -.1, .63), 43: (-.04, .13, .55), 65: (.06, .13, .55),
    75: (-.06, -.08, -.23), 23: (.06, -.08, -.23), 9: (.22, .06, -.03), 25: (-.22, .06, -.03),
    76: (.55, .02, -.22), 24: (-.55, .02, -.22), 19: (0, .04, .29), 42: (0, .04, .29),
    35: (0, .14, .15), 51: (0, .14, .15), 17: (.12, 0, -.06), 21: (-.12, 0, -.06),
    52: (.73, -.12, -.34), 36: (-.73, -.12, -.34), 54: (.58, -.12, -.23), 37: (-.58, -.12, -.23),
}


def refine_skin(character, texture):
    settings = character.get_editor_property("skin_settings").copy()
    settings.skin.face_texture_index = texture
    settings.skin.u = .274
    settings.skin.v = .443
    settings.skin.roughness = 1.115
    settings.freckles.density = .46
    settings.freckles.strength = .18
    settings.accents.cheeks.redness = .533
    settings.accents.cheeks.saturation = .485
    settings.accents.under_eye.lightness = .535
    settings.accents.lips.redness = .54
    SUBSYSTEM.commit_skin_settings(character, settings)
    eyes = character.get_editor_property("eyes_settings").copy()
    for eye in (eyes.eye_left, eyes.eye_right):
        eye.iris.global_tint = ue.LinearColor(.89, .905, .94, 1.)
        eye.pupil.dilation = 1.01
    SUBSYSTEM.commit_eyes_settings(character, eyes)


# Taper the mandibular angle and the sides of the chin independently.
# Drive the alar and tip pairs with the centre to keep a continuous surface.
CONTOUR = {
    19: (0, .11, .41), 42: (0, .11, .41), 25: (-.28, .03, -.28), 9: (.28, .03, -.28),
    23: (.24, 0, -.25), 75: (-.24, 0, -.25), 24: (-.44, 0, .04), 76: (.44, 0, .04),
    98: (1.64, .32, .41), 99: (-1.64, .32, .41), 1: (1.2, .15, .35), 27: (-1.2, .15, .35),
    103: (-1.45, .15, .31), 104: (1.45, .15, .31), 61: (1.36, .12, .19), 41: (-1.36, .12, .19),
    118: (1.16, .21, .04), 117: (-1.16, .21, .04), 119: (1.2, .11, .04), 120: (-1.2, .11, .04),
    60: (0, .19, -.28), 83: (1.05, .15, 0), 82: (-1.05, .15, 0),
    90: (-.53, .41, .37), 91: (.53, .41, .37), 68: (-.16, .43, .35), 72: (.16, .43, .35),
    62: (.19, -.15, .57), 63: (.09, .08, .34), 96: (.01, .13, .65), 97: (.2, .13, .65),
    109: (.16, .23, .46), 110: (.02, .23, .46), 65: (-.22, .02, .27), 43: (.31, .02, .27),
    46: (.17, -.21, .16), 30: (-.17, -.21, .14), 48: (0, .07, .24), 4: (0, .08, .25),
    3: (0, -.08, .58), 8: (0, 0, .33), 15: (0, 0, .33), 93: (.18, -.19, .12), 92: (-.18, -.19, .12),
}


# Reduce the tip-to-ala height difference seen in both three-quarter views.
BALANCE = {
    43: (-.21, .24, 1.26), 65: (.28, .24, 1.26), 109: (-.08, .07, .52), 110: (.14, .07, .52),
    62: (.13, .16, -.74), 63: (.08, .18, -.48), 96: (0, .09, -.52), 97: (.14, .09, -.52),
    68: (0, .04, .15), 72: (0, .04, .15), 22: (-.26, -.41, 0), 64: (.26, -.41, 0),
    10: (-.41, .52, .57), 16: (.41, .52, .57), 2: (-.56, .53, .18), 28: (.56, .53, .18),
    90: (0, .36, .18), 91: (0, .36, .18), 30: (.14, -.18, .24), 46: (-.14, -.18, .28),
    48: (0, .11, .21), 3: (0, -.04, .48), 8: (0, 0, .32), 15: (0, 0, .32),
    51: (0, .04, .23), 35: (0, .04, .23), 21: (0, 0, -.09), 17: (0, 0, -.09),
    9: (.25, 0, -.23), 25: (-.25, 0, -.23), 76: (.37, 0, -.12), 24: (-.37, 0, -.12),
    83: (1.45, 0, 0), 82: (-1.45, 0, 0), 81: (1., 0, 0), 80: (-1., 0, 0),
}


# Front-view checks on V13 show a narrow silhouette even at the photo's resolution.
# Targets below are solver inputs in cm. Avoid moving the eyes and chin vertically.
WIDTH = {
    64: (-1.34, -.12, 0), 22: (1.34, -.12, 0), 91: (-1.72, .32, .06), 90: (1.72, .32, .06),
    2: (-1.52, .30, .12), 28: (1.52, .30, .12), 98: (-1.48, .08, 0), 99: (1.48, .08, 0),
    1: (-1.12, .24, .14), 27: (1.12, .24, .14), 104: (-.92, .08, 0), 103: (.92, .08, 0),
    61: (-1.04, .17, 0), 41: (1.04, .17, 0), 119: (-.65, 0, .08), 120: (.65, 0, .08),
    118: (-.54, .07, 0), 117: (.54, .07, 0), 60: (0, -.16, 0),
    69: (-.56, .06, 0), 73: (.56, .06, 0), 10: (-.32, .25, .07), 16: (.32, .25, .07),
}
RELAX = {
    62: (.07, -.18, .94), 63: (.08, .02, 1.12), 65: (-.26, .03, .61), 43: (.32, .03, .61),
    97: (-.03, -.11, .66), 96: (.13, -.11, .66), 110: (-.08, 0, .87), 109: (.18, 0, .87),
    46: (.62, .26, -.38), 30: (-.62, .26, -.42), 45: (.18, .04, .48), 29: (-.18, .04, .48),
    47: (.16, .03, .60), 32: (-.16, .03, .60), 48: (0, .06, 1.06), 4: (0, .11, .95),
    3: (0, -.08, 1.68), 8: (.16, -.04, .98), 15: (-.16, -.04, .98),
    93: (.21, .14, .20), 92: (-.21, .14, .20),
}


# V14 and V15 overcorrected the mouth corners and lower jaw. Move the
# middle of the lip line up with the corners, and spread the upper cheeks.
GENTLE = {
    64: (-2.32, -.18, .12), 22: (2.32, -.18, .12), 91: (-2.44, .57, .12), 90: (2.44, .57, .12),
    69: (-1.48, .15, 0), 73: (1.48, .15, 0), 115: (-.65, .11, 0), 116: (.65, .11, 0),
    2: (-1.18, .59, .23), 28: (1.18, .59, .23), 98: (-.61, .19, .32), 99: (.61, .19, .32),
    1: (-.54, .18, .42), 27: (.54, .18, .42), 104: (-.50, .08, .12), 103: (.50, .08, .12),
    61: (-1.08, .21, .18), 41: (1.08, .21, .18), 119: (-.92, .05, .12), 120: (.92, .05, .12),
    118: (-.82, .12, .09), 117: (.82, .12, .09), 60: (0, -.32, 0),
    10: (-.48, .48, .46), 16: (.48, .48, .46),
    62: (.09, -.23, 1.07), 63: (.08, -.11, .99), 65: (-.42, .06, .58), 43: (.48, .06, .58),
    97: (-.12, -.12, .65), 96: (.22, -.12, .65), 110: (-.34, .12, .54), 109: (.44, .12, .54),
    46: (.29, .14, .12), 30: (-.29, .14, .09), 45: (.03, .05, .64), 29: (-.03, .05, .64),
    47: (.06, .09, .66), 32: (-.06, .09, .66), 48: (0, .07, .70), 4: (0, .12, .66),
    3: (0, -.04, .99), 8: (.08, .01, .90), 15: (-.08, .01, .90),
    93: (.09, .06, .07), 92: (-.09, .06, .07),
    9: (.13, .04, -.39), 25: (-.13, .04, -.39), 75: (0, -.13, -.23), 23: (0, -.13, -.23),
}


# The central lip points responded more than the lateral points on V16.
# Support the smile with the lip sides and upper cheek instead of another
# central lift. Keep the cheek contour separate from the mandibular angle.
MIDFACE = {
    64: (-1.58, -.34, .18), 22: (1.58, -.34, .18), 91: (-1.45, .46, .18), 90: (1.45, .46, .18),
    69: (-.79, 0, 0), 73: (.79, 0, 0), 2: (-.64, .58, .53), 28: (.64, .58, .53),
    1: (-.23, .15, .58), 27: (.23, .15, .58), 98: (-.17, .10, .44), 99: (.17, .10, .44),
    61: (-.34, .07, .36), 41: (.34, .07, .36), 119: (-.35, .09, .21), 120: (.35, .09, .21),
    10: (-.36, .72, .73), 16: (.36, .72, .73), 68: (-.10, .26, .31), 72: (.10, .26, .31),
    46: (-.08, -.29, .57), 30: (.08, -.29, .51), 45: (.02, .16, .92), 29: (-.02, .16, .92),
    47: (0, .17, 1.03), 32: (0, .17, 1.03), 48: (0, .04, .19), 4: (0, .06, .18),
    3: (0, .08, -.06), 8: (0, .14, .45), 15: (0, .14, .45),
    62: (.12, -.15, .65), 63: (.04, .09, .89), 65: (-.18, .13, .72), 43: (.23, .13, .72),
    97: (-.11, -.10, .43), 96: (.19, -.10, .43), 110: (-.24, .17, .48), 109: (.31, .17, .48),
    75: (0, -.12, -.35), 23: (0, -.12, -.35), 9: (.21, 0, -.31), 25: (-.21, 0, -.31),
    52: (.39, .06, -.68), 36: (-.39, .06, -.68), 54: (.35, .06, -.67), 37: (-.35, .06, -.67),
}


def local_skin(c):
    """Keep the V17 native texture set. Compare this variant with the same mip policy."""
    s = c.get_editor_property("skin_settings").copy()
    s.skin.roughness = 1.086
    s.skin.u = .248
    s.skin.v = .434
    s.freckles.strength = .235
    s.freckles.density = .49
    s.accents.under_eye.lightness = .56
    s.accents.cheeks.redness = .542
    s.accents.cheeks.lightness = .555
    s.accents.lips.saturation = .505
    SUBSYSTEM.commit_skin_settings(c, s)


def solve_portrait(c):
    """Bound each step and remeasure the 3D controls after the MetaHuman solve."""
    config = json.loads((RIDER / "Source/v19_targets.json").read_text(encoding="utf-8"))
    if config["version"] != "v19" or config["units"] != "cm":
        raise ValueError("Wrong target file")
    delta = {int(k): ue.Vector(*v) for k,v in config["delta"].items()}
    initial = SUBSYSTEM.get_face_landmarks(character=c)
    if len(initial) != 125 or abs(initial[62].x) > .5 or initial[19].x < 2:
        raise ValueError("Unexpected facial layout")
    goals = {i: initial[i] + v for i,v in delta.items()}
    for step in range(4):
        points = SUBSYSTEM.get_face_landmarks(character=c)
        errors = [goal - points[i] for i,goal in goals.items()]
        rms = (sum(v.x*v.x + v.y*v.y + v.z*v.z for v in errors)/len(errors)) ** .5
        ue.log(f"RIDGEFIT step={step} control_rms_mm={10*rms:.4f}")
        if step == 3 or rms < .045:
            break
        gain = (2.15, 1.6, 1.15)[step]
        def limit(x):
            return max(-.65, min(.65, gain*x))
        SUBSYSTEM.translate_face_landmarks(character=c, landmark_indices=list(goals),
            deltas=[ue.Vector(limit(v.x), limit(v.y), limit(v.z)) for v in errors])
        SUBSYSTEM.commit_face_state(character=c)
    settings = c.get_editor_property("skin_settings").copy()
    settings.freckles.density = .42
    settings.freckles.strength = .195
    SUBSYSTEM.commit_skin_settings(c, settings)


# V19's nose and lip height moved little under a uniform gain. Use a
# separate bounded correction there, retaining the V19 temple width.
REPROJECT = {
    5: (0, -.17, .49), 62: (.08, -.28, 1.14), 63: (.03, .03, 1.35),
    97: (-.08, -.16, .76), 96: (.17, -.16, .76), 110: (-.08, .04, .91), 109: (.17, .04, .91),
    65: (.17, .16, .97), 43: (-.12, .16, .97), 68: (-.09, .38, .65), 72: (.09, .38, .65),
    31: (.22, .12, .12), 18: (-.22, .12, .12), 42: (.09, .17, .31), 19: (-.09, .17, .31),
    51: (.08, .22, .16), 35: (-.08, .22, .16), 49: (0, .11, .29), 33: (0, .11, .29),
    75: (-.15, -.08, .22), 23: (.15, -.08, .22), 57: (0, -.14, .19),
    9: (-.05, 0, -.24), 25: (.05, 0, -.24), 76: (.27, 0, -.28), 24: (-.27, 0, -.28),
    91: (-.91, .41, .52), 90: (.91, .41, .52), 64: (-1.23, -.32, .36), 22: (1.23, -.32, .36),
    2: (-.17, .42, .59), 28: (.17, .42, .59), 98: (.44, 0, .43), 99: (-.44, 0, .43),
    1: (.46, .17, .54), 27: (-.46, .17, .54), 61: (-.53, .16, .35), 41: (.53, .16, .35),
    60: (0, -.14, .46), 119: (-.23, .04, .23), 120: (.23, .04, .23),
    46: (-.02, -.16, .64), 30: (.02, -.16, .57), 10: (-.46, .82, .71), 16: (.46, .82, .71),
    47: (.04, 0, .79), 32: (-.04, 0, .79), 48: (0, .05, .39), 4: (0, .06, .46),
    45: (0, 0, .69), 29: (0, 0, .69), 3: (0, -.10, .61), 8: (.07, 0, .72), 15: (-.07, 0, .72),
    54: (.54, 0, -.56), 37: (-.54, 0, -.56), 52: (.61, 0, -.42), 36: (-.61, 0, -.42),
}


# Preserve the V21 sources. Round the lateral cheek transition in profile,
# keep the eye line level and compensate for the lower left lip corner.
PROFILE = {
    64: (.25, -1.32, -.18), 22: (-.25, -1.32, -.18),
    91: (.07, -.42, -.38), 90: (-.07, -.42, -.38),
    10: (.15, -.73, .32), 16: (-.15, -.73, .32), 68: (0, -.27, .11), 72: (0, -.27, .11),
    1: (.35, .05, .38), 27: (-.35, .05, .38), 98: (.69, .04, .17), 99: (-.69, .04, .17),
    2: (.46, -.21, .23), 28: (-.46, -.21, .23), 61: (-.61, .28, .05), 41: (.61, .28, .05),
    119: (-.37, -.04, .18), 120: (.37, -.04, .18), 60: (0, -.38, .19),
    21: (.39, .06, .03), 17: (-.39, .06, .03), 31: (.35, .04, 0), 18: (-.35, .04, 0),
    42: (.44, .06, .01), 19: (-.44, .06, .01), 51: (.42, .08, .04), 35: (-.42, .08, .04),
    49: (.38, .04, .03), 33: (-.38, .04, .03), 50: (.38, .03, .01), 34: (-.38, .03, .01),
    9: (.16, -.12, .21), 25: (-.16, -.12, .21), 76: (.14, .12, .22), 24: (-.14, .12, .22),
    75: (.08, -.09, -.14), 23: (-.08, -.09, -.14),
    62: (.12, .47, -.62), 97: (.12, .36, -.41), 96: (-.04, .36, -.41),
    63: (.21, .09, .55), 65: (.34, -.26, .46), 43: (-.26, -.26, .46),
    110: (.18, .17, -.06), 109: (-.1, .17, -.06), 5: (0, .07, .08),
    46: (.07, .44, 1.04), 30: (-.07, .51, .51), 47: (-.05, .14, .18), 32: (.05, .14, .09),
    45: (0, -.09, -.11), 29: (0, -.09, -.17), 48: (0, -.04, -.12),
    4: (0, -.02, -.32), 3: (-.06, -.23, .35), 8: (-.17, -.16, .19), 15: (.17, -.16, .14),
}


# V22 narrowed eye spacing and overcorrected the lower lip. Restore eye
# spacing from V21 and soften the cheek without narrowing the jaw angle.
SOFT_PROFILE = {
    64: (-.56, -1.12, -.04), 22: (.56, -1.12, -.04),
    91: (-.84, -.48, -.14), 90: (.84, -.48, -.14),
    10: (.12, -.52, .19), 16: (-.12, -.52, .19),
    2: (-.46, -.07, .24), 28: (.46, -.07, .24),
    61: (-.88, .28, .05), 41: (.88, .28, .05), 119: (-.28, .03, .05), 120: (.28, .03, .05),
    60: (0, -.29, .21), 21: (-.13, .05, -.05), 17: (.13, .05, -.05),
    42: (-.12, .08, -.12), 19: (.12, .08, -.12), 51: (-.09, .08, -.05), 35: (.09, .08, -.05),
    9: (.06, -.09, .17), 25: (-.06, -.09, .17), 76: (.25, .16, .29), 24: (-.25, .16, .29),
    75: (.03, -.12, -.08), 23: (-.03, -.12, -.08),
    62: (.12, .46, -.11), 97: (.08, .34, -.04), 96: (-.04, .34, -.04),
    63: (.17, .15, .94), 65: (.25, -.13, .59), 43: (-.17, -.13, .59),
    110: (.15, .22, .32), 109: (-.08, .22, .32), 5: (0, .14, .05),
    46: (.13, .25, .68), 30: (-.13, .35, .31), 47: (-.04, .08, .18), 32: (.04, .08, .12),
    45: (0, -.09, .08), 29: (0, -.09, .08), 48: (0, -.03, .09),
    4: (0, -.02, .04), 3: (-.06, -.12, .24), 8: (-.10, -.1, .17), 15: (.10, -.1, .14),
}


VARIANTS = {
    "v1": ("baseA", FIT, ("S_BobLayered", "M_FlatThick", .64)),
    "v2": ("baseA", FIT, ("S_SweptUp", "M_Thick", .62)),
    "v3": ("v2", SOFT, ("S_SweptUp", "M_Messy", .56)),
    "v4": ("v3", FINISH, ("S_SweptUp", "M_FlatThick", .54)),
    "v5": ("v4", DETAIL, ("S_SweptUp", "M_FlatThick", .53, .56)),
    "v6": ("v5", {}, None),
    "v7": ("v5", {}, None),
    "v8": ("v7", PORTRAIT, ("S_SweptUp", "M_Messy", .46, .57)),
    "v9": ("v6", PORTRAIT, ("S_SweptUp", "M_FlatThick", .47, .45)),
    "v10": ("v9", REFINE, ("S_SweptUp", "M_Natural", .555, .74)),
    "v11": ("v9", REFINE, ("S_SweptUp", "M_Full", .56, .70)),
    "v12": ("v11", CONTOUR, ("S_SweptUp", "M_Full", .555, .88)),
    "v13": ("v12", BALANCE, ("S_SweptUp", "M_Dense", .565, .75)),
    "v14": ("v13", {**WIDTH, **RELAX}, None),
    "v15": ("v14", WIDTH, None),
    "v16": ("v13", GENTLE, None),
    "v17": ("v16", MIDFACE, None),
    "v18": ("v17", {}, None),
    "v19": ("v18", {}, None),
    "v20": ("v19", REPROJECT, None),
    "v21": ("v20", {}, None),
    "v22": ("v21", PROFILE, None),
    "v23": ("v21", SOFT_PROFILE, None),
}
BATCHES = {
    "sources": ("baseA", "baseB"), "fit": ("v1", "v2"), "slim": ("v3",),
    "review": ("v3", "v4"), "final": ("v4", "v5"), "surface": ("v5", "v6", "v7"),
    "portrait": ("v8", "v9", "v5"), "refine": ("v10", "v11"),
    "studio": ("v5", "v13"), "neutral": ("v5", "v13"),
}


def candidate(label):
    path = PREFIX + label[0].upper() + label[1:]
    entry = {"label": label, "asset": path}
    if LIB.does_asset_exist(path):
        return entry
    if label == "v21":
        raise RuntimeError("Restore the V21 source archive or run the explicit texture download first")
    if label in PRESETS:
        name, hair = PRESETS[label]
        source, edits, options = OPTIONAL + "Presets/" + name, {}, (hair,)
    else:
        parent, edits, options = VARIANTS[label]
        source = candidate(parent)["asset"]
    c = LIB.duplicate_asset(source, path)
    if not c or not SUBSYSTEM.try_add_object_to_edit(c):
        raise RuntimeError(path)
    try:
        if edits:
            points = SUBSYSTEM.get_face_landmarks(character=c)
            if len(points) != 125 or abs(points[62].x) > .5 or points[19].x < 2:
                raise RuntimeError("Unexpected facial landmark layout")
            SUBSYSTEM.translate_face_landmarks(character=c, landmark_indices=list(edits),
                                               deltas=[ue.Vector(*v) for v in edits.values()])
            SUBSYSTEM.commit_face_state(character=c)
        if label == "v3":
            adjust_body(c, BODY)
        if label == "v5":
            adjust_body(c, {**BODY, "Bicep": 29.5, "Neck Length": 10.6, "Across Shoulder": 35.5})
        if label in ("v6", "v7"):
            tune_surface(c, label == "v7")
        if label in ("v10", "v11"):
            refine_skin(c, 28 if label == "v10" else 17)
        if label == "v18":
            local_skin(c)
        if label == "v19":
            solve_portrait(c)
        if label == "v20":
            eyes = c.get_editor_property("eyes_settings").copy()
            for eye in (eyes.eye_left, eyes.eye_right):
                eye.iris.global_tint = ue.LinearColor(.60, .67, .70, 1.)
                eye.pupil.dilation = 1.04
            SUBSYSTEM.commit_eyes_settings(c, eyes)
        if options:
            style(c, *options)
        else:
            SUBSYSTEM.assemble_for_preview(character=c)
        if not LIB.save_loaded_asset(c, only_if_is_dirty=False):
            raise RuntimeError(path)
    finally:
        SUBSYSTEM.remove_object_to_edit(c)
    return entry


class RiderReview(qa.Review):
    def open_asset(self, entry):
        self.job["landmark_count"] = self.job["counts"][entry["label"]]
        super().open_asset(entry)
        self.extra_warmups = 2
        data = self.report["assets"][entry["label"]]
        if self.job.get("face_resident"):
            face = next(comp for comp in self.actor.get_components_by_class(ue.SkeletalMeshComponent)
                        if comp.get_name() == "Face")
            face.set_editor_property("force_mip_streaming", True)
            data["force_mip_streaming"] = bool(face.get_editor_property("force_mip_streaming"))
            if entry["label"] in ("v21", "v22", "v23"):
                data["high_resolution_sources"] = bool(self.character.has_high_resolution_textures)
        path = Path(ue.Paths.project_content_dir()) / (entry["asset"].removeprefix("/Game/") + ".uasset")
        data["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        skin = self.character.get_editor_property("skin_settings")
        eyes = self.character.get_editor_property("eyes_settings")
        data["surface"] = {
            "texture": skin.skin.face_texture_index, "uv": [skin.skin.u, skin.skin.v],
            "roughness": skin.skin.roughness, "freckles": [str(skin.freckles.mask), skin.freckles.strength],
            "pupils": [eyes.eye_left.pupil.dilation, eyes.eye_right.pupil.dilation],
        }
        constraints = SUBSYSTEM.get_body_constraints(character=self.character)
        height = next(c for c in constraints if str(c.get_editor_property("name")) == "Height")
        data["body_targets"] = {str(x.get_editor_property("name")): float(x.get_editor_property("target_measurement"))
                                for x in constraints if x.get_editor_property("is_active")}
        data["height_setting_cm"] = float(height.get_editor_property("target_measurement"))
        data["height_constrained"] = bool(height.get_editor_property("is_active"))

    def advance(self):
        # A cold groom binding can still be missing on the second 4K frame.
        # Repeat the driver's throwaway capture before accepting the front view.
        warming = self.warming_groom
        super().advance()
        if warming and not self.warming_groom and self.extra_warmups:
            self.extra_warmups -= 1
            self.warming_groom = True

    def frame_view(self, view):
        data = self.report["assets"][self.job["assets"][self.label_index]["label"]]
        # The first frame can still expose the temporary 32 px resources.
        if data.get("high_resolution_sources") and not self.warming_groom and view[0] == "front":
            face = next(comp for comp in self.actor.get_components_by_class(ue.SkeletalMeshComponent)
                        if comp.get_name() == "Face")
            mat = face.get_material(0)
            data["face_textures"] = {}
            for key in ("Basecolor", "Normal", "Cavity"):
                tex = mat.get_texture_parameter_value(key)
                if isinstance(tex, ue.Texture2D):
                    data["face_textures"][key] = [tex.get_name(), int(tex.blueprint_get_size_x()),
                                                  int(tex.blueprint_get_size_y())]
            ue.log(f"RIDGEFIT warm textures={data['face_textures']}")
        points = data["points"]
        center = round(max(p[2] for p in points) - 11.6, 2)
        data["camera_center_cm"] = center
        z = view[4]
        super().frame_view((*view[:4], center + z if z < 20 else z))


def portrait_lights(review):
    weights = {"Key": .10, "Fill": .13, "Front": .28, "Outline": .5}
    for actor in review.actors.get_all_level_actors():
        name = actor.get_actor_label()
        if name in weights:
            light = actor.get_component_by_class(ue.DirectionalLightComponent)
            light.set_editor_property("intensity", light.get_editor_property("intensity") * weights[name])
    panels = [
        ("Window", 18, 54, 155, 112, 132, 7.6, (255, 248, 240)),
        ("Bounce", 4, 137, 145, 108, 86, 2.3, (224, 238, 255)),
        ("Edge", 25, -45, 165, 75, 120, 6., (255, 247, 234)),
    ]
    if review.job["phase"] != "portrait":
        panels[:2] = [
            ("Window", 22, 48, 155, 81, 97, 10.5, (255, 250, 246)),
            ("Bounce", 0, 156, 152, 165, 145, 1.7, (220, 237, 255)),
        ]
    if review.job["phase"] == "studio":
        panels = [(name, p, 180 - y, d, w, h, energy, color)
                  for name, p, y, d, w, h, energy, color in panels]
    for name, pitch, yaw, distance, width, height, intensity, color in panels:
        point, rotation = qa.position_and_rotation(pitch, yaw, distance, ue.Vector(0, 0, 166))
        actor = review.actors.spawn_actor_from_class(ue.RectLight, point, rotation)
        actor.set_actor_label(name)
        light = actor.get_component_by_class(ue.RectLightComponent)
        light.set_mobility(ue.ComponentMobility.MOVABLE)
        for key, value in (("intensity_units", ue.LightUnits.CANDELAS), ("intensity", intensity),
                           ("source_width", width), ("source_height", height), ("attenuation_radius", 480.),
                           ("light_color", ue.Color(*color))):
            light.set_editor_property(key, value)
    review.report.update(light_multiplier=weights, rect_lights=panels)


def run():
    phase = os.environ.get("RIDGE_RIDER_PHASE", "sources")
    refs = json.loads((REF / "sources.json").read_text(encoding="utf-8-sig"))
    for ref in refs:
        if hashlib.sha256((REF / ref["file"]).read_bytes()).hexdigest() != ref["sha256"]:
            raise RuntimeError("Review reference changed: " + ref["file"])
    labels = BATCHES[phase]
    single = os.environ.get("RIDGE_SINGLE_REVIEW") == "1"
    if single:
        variant = os.environ["RIDGE_RIDER_VARIANT"]
        if phase not in ("studio", "neutral") or variant not in VARIANTS:
            raise ValueError((phase, variant))
        labels = (variant,)
    elif phase in ("studio", "neutral"):
        variant = os.environ.get("RIDGE_RIDER_VARIANT", "v13")
        if variant == "width":
            labels = ("v13", "v14", "v15")
        elif variant in ("v14", "v15", "v16", "v17"):
            labels = ("v13", variant)
        elif variant == "v12":
            labels = ("v5", variant)
        elif variant != "v13":
            raise ValueError(variant)
    items = [candidate(label) for label in labels]
    sizes = {entry["label"]: 85 if entry["label"] == "baseB" else 125 for entry in items}
    settings = {
        "studio": "/Game/CharacterReview/ReviewStudio", "image_size": 3840, "image_height": 2160,
        "counts": sizes, "landmark_count": sizes[items[0]["label"]], "assets": items, "refs": refs, "phase": phase,
        "views": [("front", 1, 90, 120, 0), ("quarter", 1, 53, 120, 0)],
        "regions": {"brow": [9, 23, 24, 25, 57, 75, 76], "nose_tip": [62], "alae": [43, 65],
                    "eyelids": [18, 19, 31, 33, 34, 35, 42, 49, 50, 51], "cheek": [22, 64],
                    "mouth": [3, 4, 8, 15, 29, 30, 32, 45, 46, 47, 48], "jaw": [1, 2, 27, 28],
                    "lower_jaw": [41, 61, 98, 99, 103, 104], "chin_sides": [117, 118, 119, 120],
                    "chin": [60], "neck": [80, 81, 82, 83]},
    }
    if phase == "sources":
        settings["regions"] = {}
    if phase == "slim":
        settings["views"] += [("body", 0, 90, 680, 90), ("body-side", 0, 0, 680, 90)]
    if phase in ("review", "final", "studio"):
        settings["views"] = [(name, pitch, yaw, 120, 1 if pitch > 10 else 0)
                             for name, pitch, yaw, _, _ in qa.VIEWS]
        settings["views"] += [(f"body-{i * 45:03d}", 0, 90 - i * 45, 680, 90) for i in range(8)]
        settings["displacement_limits_mm"] = {"eyelids": 1., "nose_tip": 3., "chin": 3., "jaw": 4.}
    if single:
        settings["face_resident"] = True
        settings["pool_mb"] = 3000
        if os.environ.get("RIDGE_HEAD_DRAFT") == "1":
            settings["views"] = settings["views"][:2]
    review = RiderReview(settings)
    if single:
        ue.SystemLibrary.execute_console_command(review.editor.get_editor_world(), "r.Streaming.PoolSize 3000")
    if phase in ("portrait", "refine", "studio"):
        portrait_lights(review)
    else:
        for actor in review.actors.get_all_level_actors():
            if actor.get_actor_label() in ("Key", "Fill", "Front", "Outline"):
                light = actor.get_component_by_class(ue.DirectionalLightComponent)
                if light:
                    light.set_editor_property("intensity", light.get_editor_property("intensity") * .38)
        review.report["light_multiplier"] = .38
    ue.SystemLibrary.execute_console_command(review.editor.get_editor_world(), "r.ExposureOffset -1.85")
    review.report["exposure_offset"] = -1.85
    review.deadline += 420  # Cold texture and groom caches can take several minutes.
    review.run()


if __name__ == "__main__":
    run()
