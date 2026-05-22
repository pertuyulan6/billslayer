"""IaCMigrator — turn Optimizations into Terraform diffs against a real repo."""
from __future__ import annotations
from ..core.terraform import TFResource, replace_attr
from ..core.types import Optimization, TerraformPatch


# action → (kind hint, attr to swap, new value)
RIGHT_SIZE_RULES = {
    "ec2":  ("aws_instance",     "instance_type",  "t3.medium"),
    "rds":  ("aws_db_instance",  "instance_class", "db.r5.large"),
}


class IaCMigrator:
    def migrate(
        self,
        opts: list[Optimization],
        resources: list[TFResource],
    ) -> list[TerraformPatch]:
        patches: list[TerraformPatch] = []
        if not resources:
            return patches
        by_kind: dict[str, list[TFResource]] = {}
        for r in resources:
            by_kind.setdefault(r.kind, []).append(r)

        for opt in opts:
            if opt.action != "right-size":
                # Non-right-size optimizations get a textual note patch.
                patches.append(TerraformPatch(
                    file_path="(advisory)",
                    diff=f"# {opt.title}\n# action={opt.action} target={opt.target_resource}\n",
                    notes=opt.details,
                ))
                continue
            rule = RIGHT_SIZE_RULES.get(opt.target_resource)
            if not rule:
                continue
            kind, attr, new_val = rule
            for r in by_kind.get(kind, []):
                diff = replace_attr(r.file_path, r.name, attr, new_val)
                if diff:
                    patches.append(TerraformPatch(
                        file_path=r.file_path,
                        diff=diff,
                        notes=f"{opt.title} → {r.address}",
                    ))
        return patches
