from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    DirectoryPath,
    Field,
    StrictBool,
    StringConstraints,
)

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Gallery(Model):
    name: NonEmptyStr
    path: DirectoryPath = Field(description="Existing directory holding the media")
    recursive: StrictBool = False
    default: StrictBool = False
