
from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=1000)


class DiagramCreate(BaseModel):
    project_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=255)


class EntityCreate(BaseModel):
    diagram_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=255)
    x: int = 0
    y: int = 0


class AttributeCreate(BaseModel):
    entity_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=255)
    data_type: str = Field(min_length=1, max_length=100)
    is_primary_key: bool = False
    is_foreign_key: bool = False
    is_nullable: bool = True


class RelationshipCreate(BaseModel):
    diagram_id: int = Field(gt=0)
    source_entity_id: int = Field(gt=0)
    target_entity_id: int = Field(gt=0)
    cardinality: str = Field(pattern=r"^(1:1|1:N|N:1|N:M)$")


class DiagramPredictionRequest(BaseModel):
    diagram_id: int = Field(gt=0)
