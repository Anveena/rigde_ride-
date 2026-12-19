"""Python half of RidgeRide.Protocol.TreeProbe. Keep all inputs in the test profile."""
import argparse
from pathlib import Path
import sys
from timeit import repeat

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Protocol"))
from generate import GENERATED, python_runtime, require

python_runtime()
sys.path.insert(0, str(GENERATED))
from World import tree_probe_pb2 as schema
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
from google.protobuf.message import DecodeError


def future_type():
    # An independent descriptor pool models a newer writer with one new field.
    file = descriptor_pb2.FileDescriptorProto.FromString(schema.DESCRIPTOR.serialized_pb)
    tree = file.message_type[0]
    require(tree.name == "TreeProbe" and any(r.start <= 4 < r.end for r in tree.reserved_range)
            and "legacy_name" in tree.reserved_name, "missing reserved field or name")
    tree.field.add(name="future_note", number=100, type=descriptor_pb2.FieldDescriptorProto.TYPE_STRING,
                   label=descriptor_pb2.FieldDescriptorProto.LABEL_OPTIONAL)
    pool = descriptor_pool.DescriptorPool()
    pool.Add(file)
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("ridge.probe.TreeProbe"))


def tree():
    obj = schema.TreeProbe(schema_major=1, definition_id="spruce")
    obj.placements.add(instance_id="tree-A", definition_id="spruce", y_m=-1.25)
    obj.placements.add(instance_id="tree-B", definition_id="spruce", x_m=123.5, z_m=3.75, yaw_deg=0.)
    return obj


def write(folder):
    folder.mkdir(parents=True)
    payload = tree().SerializeToString()
    future = future_type().FromString(payload)
    future.future_note = "保留新字段"
    cases = {"python": payload, "future": future.SerializeToString(),
             "corrupt": b"\0" + payload, "truncated": payload[:-1]}
    for name in ("wrong-major", "missing-major", "duplicate", "reference", "count", "nonfinite"):
        obj = tree()
        if name == "wrong-major":
            obj.schema_major = 2
        elif name == "missing-major":
            obj.ClearField("schema_major")
        elif name == "duplicate":
            obj.placements[1].instance_id = obj.placements[0].instance_id
        elif name == "reference":
            obj.placements[1].definition_id = "unknown"
        elif name == "count":
            del obj.placements[1]
        elif name == "nonfinite":
            obj.placements[0].x_m = float("inf")
        cases[name] = obj.SerializeToString()
    for name, data in cases.items():
        if name in ("corrupt", "truncated"):
            try:
                schema.TreeProbe.FromString(data)
            except DecodeError:
                pass
            else:
                raise ValueError(f"wire negative parsed: {name}")
        (folder / f"{name}.pb").write_bytes(data)
        print("input", name, len(data))


def verify(folder):
    for name, cls in (("python", schema.TreeProbe), ("future", future_type())):
        original = cls.FromString((folder / f"{name}.pb").read_bytes())
        echo = cls.FromString((folder / f"{name}-echo.pb").read_bytes())
        require(original == echo, f"fields changed during UE round trip: {name}")
        if name == "future":
            require(echo.future_note == "保留新字段", "unknown field was discarded")
        print("PASS echo", name, "including optional field presence")
    expected = schema.TreeProbe(schema_major=1, definition_id="spruce")
    expected.placements.add(instance_id="cpp-A", definition_id="spruce", x_m=-12.125, yaw_deg=0.)
    expected.placements.add(instance_id="cpp-B", definition_id="spruce", y_m=9.25, z_m=-2.5)
    data = (folder / "cpp.pb").read_bytes()
    actual = schema.TreeProbe.FromString(data)
    require(actual == expected and actual.placements[0].HasField("yaw_deg") and
            not actual.placements[1].HasField("yaw_deg"), "UE authored message mismatch")
    print("PASS independent UE output", len(data), "bytes")
    for label, operation in (("encode", actual.SerializeToString), ("decode", lambda: schema.TreeProbe.FromString(data))):
        timings = repeat(operation, number=10000, repeat=5)
        print(f"Python {label} microseconds per message, 5 x 10000:", [round(t*100, 4) for t in timings])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["write", "verify"])
    parser.add_argument("profile", type=Path)
    args = parser.parse_args()
    (write if args.mode == "write" else verify)(args.profile / "Saved/Temp/Protocol")
