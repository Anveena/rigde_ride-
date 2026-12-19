"""Alpes daylight level. Runtime still supplies sun, sky, riders and the ride mesh."""
import unreal as ue

cutbank=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'CutbankImport')
glade=cutbank or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'GladeImport')
habitat=glade or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'HabitatImport')
banks=habitat or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'BanksImport')
outcrop=banks or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'OutcropImport')
level = '/Game/RidgeRide/Maps/Alpes/L_Alpes_'+('Cutbank' if cutbank else 'Glade' if glade else 'Habitat' if habitat else 'Banks' if banks else 'Outcrop' if outcrop else 'Daylight')
editor = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
if ue.EditorAssetLibrary.does_asset_exist(level):
    if not editor.load_level(level):
        raise RuntimeError(level)
elif not editor.new_level(level):
    raise RuntimeError(level)
existing = {a.get_actor_label():a for a in actors.get_all_level_actors()}


def spawn(cls,name,metres):
    obj = existing.get(name)
    if not obj:
        obj = actors.spawn_actor_from_class(cls,ue.Vector(*(100*v for v in metres)))
        obj.set_actor_label(name)
    obj.modify()
    return obj


cloud = spawn(ue.VolumetricCloud,'High clouds',(0,0,2300))
deck = cloud.get_component_by_class(ue.VolumetricCloudComponent)
deck.modify()
material = ue.EditorAssetLibrary.load_asset('/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst')
if not material:
    raise RuntimeError('Cloud material missing')
deck.set_editor_property('material',material)
# Cloud altitude is measured from the planet surface 2000 m below map zero.
deck.set_layer_bottom_altitude(4.15)
deck.set_layer_height(1.85)
deck.set_view_sample_count_scale(.62)
deck.set_tracing_max_distance(42.)
deck.set_sky_light_cloud_bottom_occlusion(.28)
# Distant blue air over two low saddles. Keep the playable foreground clear.
for name,pos,radius,extinction in [
        ('Air over eastern basin',(7660,-650,-210),3900,.21),
        ('Air over southern pass',(2250,-6030,-310),3090,.16),
        ('Air above western ridge',(-4700,3350,230),3100,.14)]:
    volume = spawn(ue.LocalFogVolume,name,pos)
    volume.set_actor_scale3d(ue.Vector(*[radius/5.]*3))
    local = volume.get_component_by_class(ue.LocalFogVolumeComponent)
    local.modify()
    local.set_radial_fog_extinction(extinction)
    local.set_height_fog_extinction(0.)
    local.set_fog_albedo(ue.LinearColor(.38,.55,.78,1.))
    local.set_fog_phase_g(.16)

grade = spawn(ue.PostProcessVolume,'Daylight adaptation',(0,0,0))
grade.set_editor_property('unbound',True)
grade.set_editor_property('priority',20.)
s = grade.get_editor_property('settings')
def set_grade(name,value):
    s.set_editor_property('override_'+name,True)
    s.set_editor_property(name,value)

set_grade('color_contrast',ue.Vector4(1.,1.,1.,1.018))
set_grade('color_saturation',ue.Vector4(.99,.965,1.,.87))
set_grade('color_gamma_shadows',ue.Vector4(1.01,1.,1.01,1.18))
set_grade('color_gain_shadows',ue.Vector4(1.02,1.,1.,1.055))
set_grade('film_toe',.47)
set_grade('color_gain_highlights',ue.Vector4(.994,.982,.958,.97))
set_grade('ambient_occlusion_intensity',1.28)
set_grade('ambient_occlusion_radius',86.)
set_grade('vignette_intensity',.16)
set_grade('bloom_intensity',.18)
set_grade('lens_flare_intensity',0.)
grade.set_editor_property('settings',s)
if outcrop:
    from pathlib import Path
    import runpy
    script=Path(ue.Paths.project_dir()).resolve()/'Scripts/Import/import_alpes_scatter.py'
    runpy.run_path(str(script))['populate'](actors)
    if banks:
        runpy.run_path(str(script.with_name('import_alpes_banks.py')))['place'](actors)
if not editor.save_current_level():
    raise RuntimeError('Could not save daylight')
ue.log('Alpes daylight level saved '+level)
