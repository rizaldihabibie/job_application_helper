from pydantic import BaseModel, Field


class Evidence(BaseModel):
    source: str = Field(description="Origin of the claim, e.g. 'cv' or 'jd'.")
    source_file: str = Field(description="Exact filename the text was taken from.")
    section: str | None = Field(
        default=None,
        description="Section path located by AI segmentation.",
    )
    original_text: str = Field(
        description="Exact source text; never rewritten or paraphrased."
    )
