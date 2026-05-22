"""Terraform repo introspection + minimal diff generator.

We do NOT try to be a full HCL printer. We just:
1. parse files with python-hcl2 to discover resources
2. generate unified-diff patches by line-level string substitution
   on the original file contents (preserving formatting/comments)
"""
from __future__ import annotations
import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

try:
    import hcl2  # type: ignore
except Exception:  # pragma: no cover - optional dep
    hcl2 = None


@dataclass
class TFResource:
    kind: str          # aws_instance, aws_db_instance, aws_ebs_volume, ...
    name: str
    file_path: str
    body: dict = field(default_factory=dict)

    @property
    def address(self) -> str:
        return f"{self.kind}.{self.name}"


def scan_repo(root: str | Path) -> list[TFResource]:
    """Scan a Terraform repo and return all resource blocks."""
    root = Path(root)
    out: list[TFResource] = []
    if not root.exists():
        return out
    for tf in root.rglob("*.tf"):
        try:
            content = tf.read_text()
        except Exception:
            continue
        if hcl2 is not None:
            try:
                with tf.open() as fh:
                    parsed = hcl2.load(fh)
                for block in parsed.get("resource", []) or []:
                    for kind, named in block.items():
                        for name, body in named.items():
                            out.append(TFResource(
                                kind=kind, name=name,
                                file_path=str(tf), body=body,
                            ))
                continue
            except Exception:
                pass
        # regex fallback so demo works even if hcl2 fails
        for m in re.finditer(r'resource\s+"([\w-]+)"\s+"([\w-]+)"', content):
            out.append(TFResource(kind=m.group(1), name=m.group(2),
                                  file_path=str(tf), body={}))
    return out


def replace_attr(file_path: str | Path, resource_name: str, attr: str, new_value: str) -> str:
    """Return a unified diff that swaps `attr = "..."` for `attr = "<new_value>"`
    inside the named resource block. Empty string if no change.
    """
    p = Path(file_path)
    if not p.exists():
        return ""
    original = p.read_text()
    lines = original.splitlines(keepends=True)

    # find resource start
    block_start = None
    for i, ln in enumerate(lines):
        if re.search(rf'resource\s+"\w+"\s+"{re.escape(resource_name)}"\s*\{{', ln):
            block_start = i
            break
    if block_start is None:
        return ""

    # find matching attr line within next 100 lines (cheap scope)
    new_lines = lines[:]
    pat = re.compile(rf'^(\s*){re.escape(attr)}(\s*=\s*)"[^"]*"(.*)$')
    for i in range(block_start + 1, min(block_start + 100, len(lines))):
        m = pat.match(lines[i].rstrip("\n"))
        if m:
            indent, eq, tail = m.group(1), m.group(2), m.group(3)
            new_lines[i] = f'{indent}{attr}{eq}"{new_value}"{tail}\n'
            break
    else:
        return ""

    if new_lines == lines:
        return ""
    diff = difflib.unified_diff(
        lines, new_lines,
        fromfile=f"a/{p.name}",
        tofile=f"b/{p.name}",
        n=2,
    )
    return "".join(diff)
