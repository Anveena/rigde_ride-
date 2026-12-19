"""Location of shared terrain textures, including the paired normal and mask maps."""
SHARED_SURFACES = ("T_RidgeBasin_", "T_Duff_", "T_Firn_", "T_Shale_", "T_Fissure_", "T_Habitat_", "T_Weather_")


def surface_path(path):
    name = path.rsplit("/", 1)[-1]
    if name.startswith(SHARED_SURFACES):
        return "/Game/RidgeRide/Environment/Materials/Surface/" + name
    return path
