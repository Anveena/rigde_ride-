"""Optional regional GLB inspection mesh in metres."""
import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

from build import OUT, rasters


def export(name, z, step, image):
    h, w = z.shape
    rows, cols = np.indices(z.shape, dtype=np.int32)
    uv = np.column_stack((cols.ravel()/(w-1), 1-rows.ravel()/(h-1)))
    # glTF right handed, +X east, +Y altitude, +Z south. Centre XZ in each crop.
    vertices = np.column_stack(((cols.ravel()-(w-1)/2)*step, z.ravel(), (rows.ravel()-(h-1)/2)*step))
    a = (rows*w+cols)[:-1,:-1].ravel()
    faces = np.column_stack((a,a+w,a+1,a+1,a+w,a+w+1)).reshape(-1,3)
    south, east = np.gradient(z/step)
    normals = np.column_stack((-east.ravel(), np.ones(z.size), -south.ravel()))
    normals /= np.linalg.norm(normals,axis=1,keepdims=True)
    material = PBRMaterial(baseColorTexture=image, metallicFactor=0., roughnessFactor=1.)
    surface = trimesh.Trimesh(vertices, faces, vertex_normals=normals, process=False,
                               visual=TextureVisuals(uv=uv, material=material))
    path = OUT / (name+".glb")
    surface.export(path, include_normals=True)
    check = trimesh.load_scene(path, process=False)
    if len(check.geometry)!=1 or not np.allclose(check.bounds,surface.bounds,rtol=0,atol=.001):
        raise ValueError("Mesh bounds mismatch")
    mesh = next(iter(check.geometry.values()))
    if len(mesh.faces)!=len(faces) or mesh.visual.material.baseColorTexture is None:
        raise ValueError("Incomplete mesh")
    print(name, len(mesh.faces), check.extents)


if __name__ == "__main__":
    region, _, region_photo, _ = rasters(True)
    export("LesDeuxAlpes",region,14,region_photo)
