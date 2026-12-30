"""Brand/branch data scope. Pure logic, no database access.

A role assignment is scoped to nothing (whole company), ONE brand, or ONE branch.
Read rule : you see a branch if it is yours, or it serves any brand you hold.
Write rule: you may change a branch only if it is yours, or ALL brands it serves are yours
            (so one brand manager cannot edit a branch shared with another brand).
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Scope:
    unrestricted: bool = False
    brand_ids: frozenset = field(default_factory=frozenset)
    branch_ids: frozenset = field(default_factory=frozenset)

    @classmethod
    def from_rows(cls, rows) -> "Scope":
        brands, branches = set(), set()
        for brand_id, branch_id in rows:
            if brand_id is None and branch_id is None:
                return cls(unrestricted=True)
            if brand_id is not None:
                brands.add(brand_id)
            if branch_id is not None:
                branches.add(branch_id)
        return cls(False, frozenset(brands), frozenset(branches))

    @property
    def has_access(self) -> bool:
        return self.unrestricted or bool(self.brand_ids or self.branch_ids)

    def allows(self, brand_id=None, branch_id=None) -> bool:
        if self.unrestricted:
            return True
        return ((brand_id is not None and brand_id in self.brand_ids)
                or (branch_id is not None and branch_id in self.branch_ids))

    def can_read_branch(self, branch_id: int, branch_brand_ids) -> bool:
        if self.unrestricted or branch_id in self.branch_ids:
            return True
        return any(b in self.brand_ids for b in branch_brand_ids)

    def can_write_branch(self, branch_id: int, branch_brand_ids) -> bool:
        if self.unrestricted or branch_id in self.branch_ids:
            return True
        brands = set(branch_brand_ids)
        return bool(brands) and brands <= self.brand_ids
