"""Response format of the support agent."""

from pydantic import BaseModel, ConfigDict, Field


class SupportAnswer(BaseModel):
    """Structured reply returned by the support agent for every request."""

    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=1, description="Reply shown to the customer.")
    sources: list[str] = Field(
        default_factory=list,
        description="Ids of the knowledge-base documents the answer is based on.",
    )
    needs_human: bool = Field(
        default=False,
        description=(
            "True when the knowledge base does not contain the answer and the "
            "question must be handed over to a human agent."
        ),
    )
