"""Santa Cruz V10 8 MY25, DH X01, medium MX, high chip and neutral reach.

Geometry, components and VPP exploded diagrams:
https://www.santacruzbicycles.com/pages/product-support/v-10-8-my25
https://www.santacruzbicycles.com/en-au/products/v-10-dh-x-01-2025

Coordinates are meters, -Y forward, Z=0 at ground. Unpublished sections,
link positions, contours and finish are modeling estimates.
"""

import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bike01 import anchor, batch_export_meshes, box, chain, gear, hose, material, rod, spring, sweep, wheel


REFERENCE = "https://www.santacruzbicycles.com/pages/product-support/v-10-8-my25"
WHEELBASE = 1.275
HEAD_ANGLE = math.radians(63.0)
BB = Vector((0, WHEELBASE * .5 - .450, .356))
HEAD_TOP = BB + Vector((0, -.455, .633))
HEAD_BOTTOM = HEAD_TOP - Vector((0, math.cos(HEAD_ANGLE), math.sin(HEAD_ANGLE))) * .110
FRONT_AXLE = Vector((0, -WHEELBASE * .5, .373))
REAR_AXLE = Vector((0, WHEELBASE * .5, .355))


def tubes(parts, material_type, parent, section_shape=.76):
    for name, stations in parts:
        sweep(name, stations, material_type, parent, sides=20, shape=section_shape)


def build_chassis(bike, paint, carbon, alloy, steel, rubber, orange):
    front_triangle = anchor("Carbon CC front triangle", bike)
    tubes([
        ("Tapered headstock", [(HEAD_BOTTOM, .037, .041), ((0, -.294, .935), .032, .034),
                              (HEAD_TOP, .035, .035)]),
        ("Broad tapered carbon downtube", [((0, -.310, .908), .039, .039),
             ((0, -.251, .789), .043, .045), ((0, -.207, .686), .049, .052),
             ((0, -.147, .581), .052, .055), ((0, -.068, .486), .055, .054),
             ((0, .012, .413), .055, .050), ((0, .107, .367), .061, .043),
             ((0, .167, .358), .057, .044), (BB, .052, .041)]),
        ("Shallow curved top tube", [((0, -.272, .974), .035, .036), ((0, -.199, .941), .037, .029),
             ((0, -.100, .907), .033, .024), ((0, -.004, .864), .029, .020),
             ((0, .089, .826), .028, .018), ((0, .181, .795), .027, .016),
             ((0, .264, .779), .031, .025)]),
        ("Bent seat mast", [((0, .179, .379), .054, .045), ((0, .166, .429), .044, .043),
             ((0, .169, .509), .044, .034), ((0, .203, .572), .044, .042),
             ((0, .228, .647), .045, .044), ((0, .257, .737), .032, .028),
             ((0, .280, .789), .026, .026)]),
    ], paint, front_triangle)
    tubes([
        ("Shuttle pad protection", [((0, -.168, .553), .031, .008), ((0, -.106, .480), .039, .009),
             ((0, -.025, .414), .043, .008), ((0, .058, .358), .040, .006)]),
        ("Lower downtube guard", [((0, .096, .329), .040, .009), ((0, .146, .313), .044, .008),
             ((0, .192, .313), .030, .007)]),
        ("Low profile gravity saddle", [((0, .176, .861), .018, .010), ((0, .215, .864), .022, .015),
             ((0, .266, .863), .032, .015), ((0, .308, .863), .049, .017),
             ((0, .356, .868), .070, .017), ((0, .400, .871), .058, .014),
             ((0, .422, .870), .023, .010)]),
    ], rubber, front_triangle)
    rod("31.6 mm exposed seatpost", (0, .279, .786), (0, .305, .854), .0158, alloy, front_triangle, 20)
    rod("36.4 mm seatpost collar", (0, .277, .781), (0, .282, .794), .020, carbon, front_triangle, 20)

    upper_yz = ((.235, .638), (.312, .626))
    lower_yz = ((.181, .327), (.284, .391))
    shock_low = Vector((0, .221, .377))
    shock_high = shock_low + Vector((0, -.620, math.sqrt(1 - .620 ** 2))) * .250
    upper_link = anchor("VPP upper rocker", front_triangle, (0, *upper_yz[0]))
    lower_link = anchor("VPP lower rocker and three-position chip", front_triangle, (0, *lower_yz[0]))
    swingarm = anchor("Carbon CC one-piece rear triangle", bike)

    for side in (-1, 1):
        sweep("Wide-span chainstay", [((side * .051, .276, .389), .020, .030),
              ((side * .077, .330, .376), .020, .029), ((side * .095, .410, .365), .015, .023),
              ((side * .089, .558, .355), .013, .019), ((side * .079, REAR_AXLE.y, REAR_AXLE.z), .016, .025)],
              paint, swingarm, 20, .68)
        sweep("Forward hooked seatstay", [((side * .042, .308, .627), .015, .022),
              ((side * .053, .362, .604), .017, .026), ((side * .072, .432, .543), .016, .023),
              ((side * .087, .514, .453), .012, .020), ((side * .080, .596, .376), .015, .024),
              ((side * .079, REAR_AXLE.y, REAR_AXLE.z), .018, .021)],
              paint, swingarm, 20, .70)
        sweep("Upper split rocker arm", [((side * .043, 0, 0), .011, .016),
              ((side * .047, .036, .006), .012, .017), ((side * .048, .077, -.012), .012, .018)],
              alloy, upper_link, 16, .65)
        sweep("Lower rocker side plate", [((side * .045, 0, 0), .012, .018),
              ((side * .048, .051, .013), .012, .021), ((side * .056, .103, .064), .012, .018)],
              alloy, lower_link, 16, .65)
        sweep("Forward damper clevis", [((side * .026, -.006, .457), .015, .029),
              ((side * .028, shock_high.y, shock_high.z), .012, .016)], paint, front_triangle, 16)
        box("Rear center adjustment chip", (side * .094, REAR_AXLE.y, REAR_AXLE.z), (.006, .020, .015),
            alloy, swingarm, .003)
        box("Fork bumper", (side * .049, -.263, .850), (.013, .020, .025), rubber, front_triangle, .006)
        for y, z in upper_yz + lower_yz:
            rod("Recessed pivot hardware", (side * .054, y, z), (side * .065, y, z), .011, alloy,
                front_triangle, 20)
            rod("Hex drive", (side * .064, y, z), (side * .0654, y, z), .0045, steel, front_triangle, 6)
        sweep("Saddle rail", [((side * .023, .227, .848), .003, .003),
              ((side * .028, .294, .837), .003, .003), ((side * .028, .371, .851), .003, .003)],
              steel, front_triangle, 10)

    sweep("Ribbed drive-side chainstay guard", [((.068, .313, .407), .018, .008),
          ((.084, .388, .393), .019, .008), ((.087, .505, .380), .017, .008),
          ((.086, .585, .374), .013, .008)], rubber, swingarm, 14)
    sweep("Short debris fender", [((0, .364, .603), .048, .004), ((0, .429, .665), .047, .004),
          ((0, .498, .696), .046, .003), ((0, .556, .707), .043, .003)], carbon, swingarm, 16, .67)

    damper = anchor("250 x 75 mm factory coil shock", bike)
    rod("Shock shaft", shock_low, shock_high, .009, steel, damper, 18)
    rod("Shock chamber", shock_low.lerp(shock_high, .39), shock_high, .019, alloy, damper, 22)
    for t in (.12, .83, .88):
        rod("Spring preload spacer", shock_low.lerp(shock_high, t), shock_low.lerp(shock_high, t + .035),
            .027, carbon, damper, 22)
    spring("Visible coil", shock_low.lerp(shock_high, .155), shock_low.lerp(shock_high, .84), .026, orange, damper)
    reservoir_start = shock_low.lerp(shock_high, .54) + Vector((-.043, -.018, .008))
    reservoir_end = shock_high + Vector((-.043, -.011, .016))
    rod("Piggyback reservoir", reservoir_start, reservoir_end, .015, carbon, damper, 20)
    rod("Piggyback adjustment dial", reservoir_end, reservoir_end + Vector((0, -.004, .005)),
        .013, alloy, damper, 18)
    for eye in (shock_low, shock_high):
        rod("Shock eye", eye + Vector((-.020, 0, 0)), eye + Vector((.020, 0, 0)), .013, alloy, damper, 18)
        rod("Shock eye pin", eye + Vector((-.040, 0, 0)), eye + Vector((.040, 0, 0)), .005, steel, damper, 14)
    return swingarm


def build_fork(bike, carbon, alloy, steel, bronze, rubber):
    fork = anchor("203 mm dual crown fork and steering pivot", bike, HEAD_BOTTOM)
    slope = math.cos(HEAD_ANGLE) / math.sin(HEAD_ANGLE)
    offset = .052 / math.sin(HEAD_ANGLE)

    def fork_y(z):
        return z * slope - offset

    for side in (-1, 1):
        x = side * .087
        sweep("Cast fork lower", [((side * .059, FRONT_AXLE.y - HEAD_BOTTOM.y, FRONT_AXLE.z - HEAD_BOTTOM.z), .026, .028),
              ((x, fork_y(-.455), -.455), .027, .026), ((x, fork_y(-.376), -.376), .025, .025),
              ((x, fork_y(-.292), -.292), .027, .025), ((x, fork_y(-.250), -.250), .024, .024)],
              carbon, fork, 20, .72)
        rod("Gold 40 mm suspension stanchion", (x, fork_y(-.252), -.252), (x, fork_y(.129), .129), .020,
            bronze, fork, 24)
        rod("Dust seal lip", (x, fork_y(-.255), -.255), (x, fork_y(-.235), -.235), .023, rubber, fork, 24)
        rod("Fork cap", (x, fork_y(.124), .124), (x, fork_y(.137), .137), .022, steel, fork, 18)

    for z in (.012, .110):
        y = fork_y(z)
        sweep("Machined crown bridge", [((-.111, y, z), .018, .014), ((-.080, y + .003, z), .020, .016),
              ((-.037, y + .036, z), .021, .014), ((0, y + .052, z), .022, .016),
              ((.037, y + .036, z), .021, .014), ((.080, y + .003, z), .020, .016),
              ((.111, y, z), .018, .014)], alloy, fork, 16, .68)
    sweep("Front cast wheel arch", [((-.087, fork_y(-.291) - .022, -.291), .016, .016),
          ((-.071, -.192, -.177), .012, .014), ((0, -.181, -.127), .017, .013),
          ((.071, -.192, -.177), .012, .014), ((.087, fork_y(-.291) - .022, -.291), .016, .016)],
          carbon, fork, 16)
    box("Direct mount stem", (0, .011, .131), (.028, .045, .014), alloy, fork, .006)
    half_bar = [(.0, -.008, .151, .0175), (.082, -.007, .151, .0175),
                (.163, .005, .167, .013), (.264, .024, .181, .0112), (.400, .049, .187, .0112)]
    stations = [(-x, y, z, r) for x, y, z, r in reversed(half_bar[1:])] + half_bar
    sweep("800 mm alloy handlebar", [((x, y, z), r, r) for x, y, z, r in stations], alloy, fork, 18)
    for side in (-1, 1):
        rod("Textured lock-on grip", (side * .273, .025, .182), (side * .400, .049, .187), .015, rubber, fork, 22)
        for x in (.275, .397):
            rod("Grip lock ring", (side * (x - .003), .025 + (x - .275) * .197, .185),
                (side * (x + .003), .025 + (x - .275) * .197, .185), .016, steel, fork, 16)
        box("Brake lever reservoir", (side * .245, .001, .179), (.020, .017, .011), alloy, fork, .004)
        sweep("Brake lever blade", [((side * .249, -.017, .165), .006, .005),
              ((side * .296, -.029, .157), .005, .004),
              ((side * .343, -.017, .154), .006, .005)], alloy, fork, 12)
    hose("Front hydraulic line", [(-.245, .005, .178), (-.133, -.068, .104), (-.075, -.123, -.033),
         (-.094, fork_y(-.337) - .023, -.337), (-.064, FRONT_AXLE.y - HEAD_BOTTOM.y + .075,
         FRONT_AXLE.z - HEAD_BOTTOM.z + .081)], .0030, rubber, fork)
    box("Front four-piston brake caliper", (-.050, FRONT_AXLE.y - HEAD_BOTTOM.y + .065,
        FRONT_AXLE.z - HEAD_BOTTOM.z + .080), (.018, .023, .016), alloy, fork, .004)
    return fork


def build_drivetrain(bike, carbon, alloy, steel, rubber):
    drivetrain = anchor("Direct chain drive at bottom bracket", bike)
    rod("DUB 83 mm bottom bracket shell", BB + Vector((-.0415, 0, 0)),
        BB + Vector((.0415, 0, 0)), .028, alloy, drivetrain, 22)
    rod("Crank spindle", BB + Vector((-.091, 0, 0)), BB + Vector((.091, 0, 0)), .012, steel, drivetrain, 18)
    gear("36 tooth chainring", (.064, BB.y, BB.z), .074, .0021, 36, alloy, drivetrain)
    box("Upper chain guide", (.066, BB.y - .021, BB.z + .075), (.014, .022, .010), carbon, drivetrain, .004)
    for index, teeth in enumerate((25, 23, 21, 19, 17, 15, 13)):
        gear("Seven-speed cassette sprocket", (.051 + index * .0035, REAR_AXLE.y, REAR_AXLE.z),
             .015 + .00165 * teeth, .00085, teeth, steel, drivetrain)
    upper_jockey = Vector((.064, REAR_AXLE.y - .013, REAR_AXLE.z - .054))
    lower_jockey = Vector((.064, REAR_AXLE.y - .054, REAR_AXLE.z - .093))
    gear("Upper pulley", upper_jockey, .020, .0022, 12, carbon, drivetrain)
    gear("Lower pulley", lower_jockey, .019, .0022, 12, carbon, drivetrain)
    sweep("Short cage outer plate", [((.091, REAR_AXLE.y + .013, REAR_AXLE.z - .014), .012, .019),
          ((.084, upper_jockey.y, upper_jockey.z), .011, .016),
          ((.083, lower_jockey.y, lower_jockey.z), .009, .013)], alloy, drivetrain, 14, .57)
    box("Rear derailleur body", (.099, REAR_AXLE.y + .012, REAR_AXLE.z - .025), (.014, .031, .014),
        carbon, drivetrain, .004)
    chain("Roller chain", [
        (.064, BB.y - .068, BB.z + .025), (.064, BB.y - .046, BB.z + .055), (.064, BB.y, BB.z + .073),
        (.064, REAR_AXLE.y, REAR_AXLE.z + .047), (.064, REAR_AXLE.y + .040, REAR_AXLE.z + .025),
        (.064, REAR_AXLE.y + .046, REAR_AXLE.z - .007), (.064, upper_jockey.y + .018, upper_jockey.z),
        (.064, lower_jockey.y + .013, lower_jockey.z - .014), (.064, lower_jockey.y - .013, lower_jockey.z - .014),
        (.064, BB.y, BB.z - .073), (.064, BB.y - .046, BB.z - .056), (.064, BB.y - .068, BB.z - .025),
    ], carbon, steel, drivetrain)
    for side in (-1, 1):
        crank_root = BB + Vector((side * .085, 0, 0))
        crank_end = crank_root + Vector((0, -.159 * side, -.0441 * side))
        sweep("165 mm molded crank", [(crank_root, .016, .020), (crank_root.lerp(crank_end, .28), .013, .018),
              (crank_root.lerp(crank_end, .72), .011, .014), (crank_end, .013, .016)],
              carbon, drivetrain, 18, .68)
        rod("Pedal spindle", crank_end, crank_end + Vector((side * .117, 0, 0)), .006, steel, drivetrain, 14)
        platform = crank_end + Vector((side * .063, 0, 0))
        for position in (-.041, .041):
            box("Pedal grip rail", platform + Vector((0, position, 0)), (.049, .005, .007), alloy, drivetrain, .002)
            for pin in range(5):
                base = platform + Vector((-.042 + pin * .021, position, .0075))
                rod("Grip pin", base, base + Vector((0, 0, .004)), .0015, steel, drivetrain, 6)
        for position in (-.045, .045):
            box("Pedal side rail", platform + Vector((position, 0, 0)), (.005, .042, .007), alloy, drivetrain, .002)

    box("Rear four-piston brake caliper", (-.068, REAR_AXLE.y - .051, REAR_AXLE.z + .082),
        (.016, .024, .015), alloy, drivetrain, .004)
    hose("Rear brake hose", [(.242, -.260, 1.064), (.080, -.334, 1.031), (.056, -.310, .863),
         (.050, -.252, .753), (.053, -.129, .548), (.065, .050, .386), (.087, .297, .420),
         (.066, .370, .408), (-.066, .471, .414), (-.068, REAR_AXLE.y - .055, REAR_AXLE.z + .083)],
         .0028, rubber, drivetrain)


def build(source=None):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.unit_settings.system = "METRIC"
    paint = material("Black sparkle clearcoat", (.025, .022, .031), .25, .26)
    carbon = material("Satin carbon and black alloy", (.020, .022, .027), .36, .19)
    alloy = material("Machined dark alloy", (.108, .122, .137), .31, .71)
    steel = material("Brushed steel and silver hardware", (.44, .46, .49), .27, .86)
    bronze = material("Gold suspension coating", (.61, .286, .055), .24, .72)
    orange = material("Coil powdercoat", (.70, .084, .013), .34, .16)
    tire = material("Gravity tire rubber", (.022, .020, .022), .90)
    rubber = material("Rubber protectors and saddle", (.026, .027, .031), .75)
    rim = material("Anodized alloy rims", (.039, .040, .049), .34, .58)
    bike = anchor("Santa Cruz V10 8 MY25 DH X01")
    bike["reference"] = REFERENCE
    bike["frame_size"] = "M MX / high chip / neutral reach"
    bike["wheelbase_m"] = WHEELBASE
    bike["reach_m"] = .455
    bike["stack_m"] = .633
    bike["head_angle_deg"] = math.degrees(HEAD_ANGLE)
    bike["bb_height_m"] = BB.z
    bike["front_travel_m"] = .203
    bike["rear_travel_m"] = .208
    swingarm = build_chassis(bike, paint, carbon, alloy, steel, rubber, orange)
    fork = build_fork(bike, carbon, alloy, steel, bronze, rubber)
    wheel_materials = alloy, steel, rim, tire
    wheel("29 inch front wheel", FRONT_AXLE - HEAD_BOTTOM, FRONT_AXLE.z, .311, .055, .110, wheel_materials, fork)
    wheel("27.5 inch rear wheel", REAR_AXLE, REAR_AXLE.z, .292, .0785, .100, wheel_materials, swingarm)
    build_drivetrain(bike, carbon, alloy, steel, rubber)
    if source:
        source.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(source.resolve()), compress=True)
    batch_export_meshes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    build(args.source)
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.export_scene.gltf(filepath=str(output), export_format="GLB",
                                       export_apply=True, export_extras=True)
    if "FINISHED" not in result or not output.is_file():
        raise RuntimeError(f"Failed to export {output}")


if __name__ == "__main__":
    main()
