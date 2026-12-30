from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.passwords import validate_password_strength

CODE_PATTERN = r"^[A-Za-z0-9_-]+$"

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20,
                                         pattern=CODE_PATTERN)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
NewPassword = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(validate_password_strength)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PatchModel(BaseModel):
    """PATCH body: fields may be omitted, but a field that is NOT NULL in the database
    cannot be explicitly set to null (that would otherwise surface as a confusing DB error)."""
    nullable_fields: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def _no_explicit_null(self):
        for f in self.model_fields_set:
            if getattr(self, f) is None and f not in self.nullable_fields:
                raise ValueError(f"{f} cannot be null")
        return self
