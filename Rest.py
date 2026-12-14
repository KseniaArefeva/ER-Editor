
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from digital_twin import (
    DEFAULT_MODEL_PATH,
    load_model_bundle,
    predict_duration_ms,
)
from models import Attribute, Entity, Project, Relationship
from schemas import DiagramPredictionRequest, ProjectCreate

app = FastAPI(
    title="ER Diagram Editor",
    description="REST API редактора ER-диаграмм",
    version="1.0.0"
)


@app.get("/")
def root():
    return {"message": "ER Diagram Editor API"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/projects", tags=["Projects"])
def get_projects(db: Session = Depends(get_db)):
    return db.query(Project).all()


@app.post("/projects", tags=["Projects"], status_code=201)
def create_project(
    data: ProjectCreate,
    db: Session = Depends(get_db)
):
    project = Project(**data.model_dump())
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@app.get("/projects/{id}", tags=["Projects"])
def get_project(id: int, db: Session = Depends(get_db)):
    project = db.get(Project, id)

    if project is None:
        raise HTTPException(404, "Project not found")

    return project


@app.put("/projects/{id}", tags=["Projects"])
def update_project(
    id: int,
    data: ProjectCreate,
    db: Session = Depends(get_db)
):
    project = db.get(Project, id)

    if project is None:
        raise HTTPException(404, "Project not found")

    project.name = data.name
    project.description = data.description

    db.commit()
    db.refresh(project)
    return project


@app.delete("/projects/{id}", tags=["Projects"])
def delete_project(id: int, db: Session = Depends(get_db)):
    project = db.get(Project, id)

    if project is None:
        raise HTTPException(404, "Project not found")

    db.delete(project)
    db.commit()

    return {"message": "Project deleted"}

    
from models import Diagram
from schemas import DiagramCreate


@app.get("/diagrams", tags=["Diagrams"])
def get_diagrams(db: Session = Depends(get_db)):
    return db.query(Diagram).all()


@app.post("/diagrams", tags=["Diagrams"], status_code=201)
def create_diagram(
    data: DiagramCreate,
    db: Session = Depends(get_db)
):
    if db.get(Project, data.project_id) is None:
        raise HTTPException(422, "Project not found")

    diagram = Diagram(**data.model_dump())
    db.add(diagram)
    db.commit()
    db.refresh(diagram)

    return diagram


@app.get("/diagrams/{id}", tags=["Diagrams"])
def get_diagram(id: int, db: Session = Depends(get_db)):
    diagram = db.get(Diagram, id)

    if diagram is None:
        raise HTTPException(404, "Diagram not found")

    return diagram


@app.put("/diagrams/{id}", tags=["Diagrams"])
def update_diagram(
    id: int,
    data: DiagramCreate,
    db: Session = Depends(get_db)
):
    diagram = db.get(Diagram, id)

    if diagram is None:
        raise HTTPException(404, "Diagram not found")

    if db.get(Project, data.project_id) is None:
        raise HTTPException(422, "Project not found")

    diagram.name = data.name
    diagram.project_id = data.project_id

    db.commit()
    db.refresh(diagram)

    return diagram


@app.delete("/diagrams/{id}", tags=["Diagrams"])
def delete_diagram(id: int, db: Session = Depends(get_db)):
    diagram = db.get(Diagram, id)

    if diagram is None:
        raise HTTPException(404, "Diagram not found")

    db.delete(diagram)
    db.commit()

    return {"message": "Diagram deleted"}


from models import Entity, Attribute
from schemas import EntityCreate, AttributeCreate


@app.post("/entities", tags=["Entities"], status_code=201)
def create_entity(
    data: EntityCreate,
    db: Session = Depends(get_db)
):
    if db.get(Diagram, data.diagram_id) is None:
        raise HTTPException(404, "Diagram not found")

    entity = Entity(**data.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)

    return entity


@app.get("/entities", tags=["Entities"])
def get_entities(db: Session = Depends(get_db)):
    return db.query(Entity).all()


@app.post("/attributes", tags=["Attributes"], status_code=201)
def create_attribute(
    data: AttributeCreate,
    db: Session = Depends(get_db)
):
    if db.get(Entity, data.entity_id) is None:
        raise HTTPException(404, "Entity not found")

    attribute = Attribute(**data.model_dump())
    db.add(attribute)
    db.commit()
    db.refresh(attribute)

    return attribute


@app.get("/attributes", tags=["Attributes"])
def get_attributes(db: Session = Depends(get_db)):
    return db.query(Attribute).all()



from models import Relationship
from schemas import RelationshipCreate


@app.post("/relationships", tags=["Relationships"], status_code=201)
def create_relationship(
    data: RelationshipCreate,
    db: Session = Depends(get_db)
):
    diagram = db.get(Diagram, data.diagram_id)
    source = db.get(Entity, data.source_entity_id)
    target = db.get(Entity, data.target_entity_id)

    if diagram is None:
        raise HTTPException(404, "Diagram not found")

    if source is None or target is None:
        raise HTTPException(404, "Entity not found")

    if (
        source.diagram_id != data.diagram_id
        or target.diagram_id != data.diagram_id
    ):
        raise HTTPException(
            422, "Entities must belong to the same diagram"
        )

    relationship = Relationship(**data.model_dump())

    db.add(relationship)
    db.commit()
    db.refresh(relationship)

    return relationship


@app.get("/relationships", tags=["Relationships"])
def get_relationships(db: Session = Depends(get_db)):
    return db.query(Relationship).all()



from validator import validate_diagram


@app.post("/diagrams/{id}/validate", tags=["Validation"])
def validate(id: int, db: Session = Depends(get_db)):
    if db.get(Diagram, id) is None:
        raise HTTPException(404, "Diagram not found")

    return validate_diagram(db, id)


@app.post("/predict", tags=["Digital Twin"])
def predict_validation_time(
    data: DiagramPredictionRequest,
    db: Session = Depends(get_db),
):
    if db.get(Diagram, data.diagram_id) is None:
        raise HTTPException(404, "Diagram not found")

    entities = db.query(Entity).filter_by(
        diagram_id=data.diagram_id
    ).all()
    entity_ids = [entity.id for entity in entities]
    attributes_count = (
        db.query(Attribute).filter(
            Attribute.entity_id.in_(entity_ids)
        ).count()
        if entity_ids
        else 0
    )
    relationships_count = db.query(Relationship).filter_by(
        diagram_id=data.diagram_id
    ).count()

    try:
        model_bundle = load_model_bundle(DEFAULT_MODEL_PATH)
    except FileNotFoundError as error:
        raise HTTPException(
            503,
            "Digital twin is not trained; run digital_twin.py first",
        ) from error

    estimated_duration_ms = predict_duration_ms(
        model_bundle,
        entities_count=len(entities),
        attributes_count=attributes_count,
        relationships_count=relationships_count,
    )
    ranges = model_bundle["training_ranges"]
    within_training_range = all(
        ranges[feature][0] <= value <= ranges[feature][1]
        for feature, value in (
            ("entities_count", len(entities)),
            ("attributes_count", attributes_count),
            ("relationships_count", relationships_count),
        )
    )

    return {
        "diagram_id": data.diagram_id,
        "estimated_duration_ms": estimated_duration_ms,
        "features": {
            "entities_count": len(entities),
            "attributes_count": attributes_count,
            "relationships_count": relationships_count,
        },
        "within_training_range": within_training_range,
        "model_metrics": {
            "mae_ms": model_bundle["mae_ms"],
            "rmse_ms": model_bundle["rmse_ms"],
        },
    }


from foreign_keys import check_foreign_keys


@app.post(
    "/diagrams/{id}/validate-keys",
    tags=["Validation"]
)
def validate_keys(id: int, db: Session = Depends(get_db)):
    if db.get(Diagram, id) is None:
        raise HTTPException(404, "Diagram not found")

    result = validate_diagram(db, id)

    result["errors"].extend(
        check_foreign_keys(db, id)
    )

    result["valid"] = len(result["errors"]) == 0

    return result



from sql_generator import generate_sql


@app.get(
    "/diagrams/{id}/sql",
    tags=["SQL Generation"]
)
def export_sql(id: int, db: Session = Depends(get_db)):
    if db.get(Diagram, id) is None:
        raise HTTPException(404, "Diagram not found")

    result = validate_diagram(db, id)

    errors = result["errors"] + check_foreign_keys(db, id)

    if errors:
        raise HTTPException(
            status_code=400,
            detail=errors
        )

    return {
        "diagram_id": id,
        "dialect": "PostgreSQL",
        "sql": generate_sql(db, id)
    }

from database import Base, engine
import models

@app.on_event("startup")
def initialize_database():
    Base.metadata.create_all(bind=engine)

# Мониторинг приложения
from prometheus_fastapi_instrumentator import Instrumentator

Instrumentator().instrument(app).expose(app)
