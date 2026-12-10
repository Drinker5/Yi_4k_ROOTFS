"""Compare USB struct member locations in two ARM ELF files with DWARF."""

import argparse

from elftools.dwarf.dwarf_expr import DWARFExprParser
from elftools.elf.elffile import ELFFile


STRUCTS = (
    "module", "usb_request", "usb_ep", "usb_gadget", "usb_gadget_driver",
    "usb_function", "usb_configuration", "usb_composite_dev", "usb_composite_driver",
)


def member_layout(die, parser):
    attrs = die.attributes
    offset = attrs["DW_AT_data_member_location"].value
    if not isinstance(offset, int):
        ops = parser.parse_expr(offset)
        if len(ops) != 1 or ops[0].op_name != "DW_OP_plus_uconst":
            raise ValueError(f"unsupported member location at DIE {die.offset:#x}")
        offset = ops[0].args[0]
    name = attrs.get("DW_AT_name")
    bit_fields = ("DW_AT_bit_size", "DW_AT_bit_offset", "DW_AT_data_bit_offset")
    return (name.value if name else None, offset,
            tuple((key, attrs[key].value) for key in bit_fields if key in attrs))


def layouts(path):
    result = {}
    with open(path, "rb") as stream:
        dwarf = ELFFile(stream).get_dwarf_info()
        parser = DWARFExprParser(dwarf.structs)
        for unit in dwarf.iter_CUs():
            for die in unit.iter_DIEs():
                attrs = die.attributes
                if die.tag != "DW_TAG_structure_type" or "DW_AT_byte_size" not in attrs:
                    continue
                name = attrs.get("DW_AT_name")
                if not name or name.value.decode() not in STRUCTS:
                    continue
                key = name.value.decode()
                members = [member_layout(child, parser) for child in die.iter_children()
                           if child.tag == "DW_TAG_member"]
                layout = (attrs["DW_AT_byte_size"].value, members)
                if key in result and result[key] != layout:
                    raise ValueError(f"{path}: conflicting definitions for {key}")
                result[key] = layout
    return result


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("reference")
    args.add_argument("candidate")
    options = args.parse_args()
    reference = layouts(options.reference)
    candidate = layouts(options.candidate)
    errors = 0
    for name in STRUCTS:
        if name not in reference or name not in candidate:
            print(f"{name}: missing definition")
            errors += 1
        elif reference[name] != candidate[name]:
            print(f"{name}: layout differs")
            errors += 1
        else:
            size, members = reference[name]
            print(f"{name}: {size} bytes, {len(members)} member locations match")
    raise SystemExit(bool(errors))
