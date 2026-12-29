from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Exchange(Contract):
    turn_id: UUID
    question: str = Field(min_length=1, max_length=8000)
    answer: str = Field(min_length=1, max_length=131072)
    provider: str = Field(max_length=32)
    label: str = Field(max_length=200)


class Append(Contract):
    expected: int = Field(ge=0)
    turns: list[Exchange] = Field(min_length=1, max_length=100)
    learn: StrictBool = False


class Summary(Contract):
    id: UUID
    title: str
    revision: int
    updated_at: str


class Profile(Contract):
    name: str = Field(max_length=50)
    language: str = Field(max_length=40)
    style: str = Field(pattern=r"^(concise|balanced|detailed)$")
    instructions: str = Field(max_length=2400)


class Usage(Contract):
    provider: str
    model: str
    status: str
    elapsed_ms: int
    input_tokens: int | None
    output_tokens: int | None
