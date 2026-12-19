"""Explicit Epic texture-source download for an isolated static skin trial in CharacterQuality."""
import unreal as ue


def run():
    lib = ue.EditorAssetLibrary
    mh = ue.get_editor_subsystem(ue.MetaHumanCharacterEditorSubsystem)
    original = "/Game/CharacterReview/Rider02V20"
    path = "/Game/CharacterReview/Rider02V21"
    if lib.does_asset_exist(path):
        raise RuntimeError("V21 already exists")
    c = lib.duplicate_asset(original, path)
    if not c or not mh.try_add_object_to_edit(c):
        raise RuntimeError(path)
    try:
        skin = c.get_editor_property("skin_settings").copy()
        res = skin.get_editor_property("desired_texture_sources_resolutions")
        enum = type(res.get_editor_property("face_normal"))
        four_k = next(getattr(enum, k) for k in dir(enum) if k.replace("_", "").upper() == "RES4K")
        for name in ("face_normal", "face_albedo", "face_cavity"):
            res.set_editor_property(name, four_k)
        mh.commit_skin_settings(c, skin)
        params = ue.MetaHumanCharacterTextureRequestParams()
        params.set_editor_property("blocking", True)
        params.set_editor_property("report_progress", False)
        mh.request_texture_sources(c, params)
        if not c.has_high_resolution_textures:
            raise RuntimeError("High resolution sources unavailable. V20 unchanged.")
        if not lib.save_loaded_asset(c, only_if_is_dirty=False):
            raise RuntimeError(path)
        ue.log("RIDGEFIT texture download saved to V21")
    finally:
        mh.remove_object_to_edit(c)


if __name__ == "__main__":
    run()

