"""Generate `src/bondpx_core/src/codes.rs` from `bondpx.models.enums` (T-202)."""

from __future__ import annotations

import sys
from enum import IntEnum
from pathlib import Path

from bondpx.models.enums import RUST_EXPORTED_ENUMS


def _to_pascal(name: str) -> str:
    return "".join(part.capitalize() for part in name.lower().split("_"))


def render_codes_rs(enums: tuple[type[IntEnum], ...] = RUST_EXPORTED_ENUMS) -> str:
    lines: list[str] = [
        "// GENERATED - do not edit. Run `uv run python scripts/gen_codes.py` to regenerate.",
        "",
    ]
    for enum_cls in enums:
        rust_name = enum_cls.__name__
        lines.append("#[repr(i32)]")
        lines.append("#[derive(Debug, Clone, Copy, PartialEq, Eq)]")
        lines.append(f"pub enum {rust_name} {{")
        for member in enum_cls:
            lines.append(f"    {_to_pascal(member.name)} = {int(member)},")
        lines.append("}")
        lines.append("")
        lines.append(f"impl {rust_name} {{")
        lines.append("    pub fn from_i32(v: i32) -> Option<Self> {")
        lines.append("        match v {")
        for member in enum_cls:
            lines.append(f"            {int(member)} => Some(Self::{_to_pascal(member.name)}),")
        lines.append("            _ => None,")
        lines.append("        }")
        lines.append("    }")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    out_path = Path(__file__).resolve().parent.parent / "src" / "bondpx_core" / "src" / "codes.rs"
    content = render_codes_rs()
    out_path.write_text(content, encoding="utf-8", newline="\n")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
