
from models import Entity, Attribute, Relationship


def validate_diagram(db, diagram_id):
    errors = []
    warnings = []

    entities = db.query(Entity).filter_by(
        diagram_id=diagram_id
    ).all()

    relationships = db.query(Relationship).filter_by(
        diagram_id=diagram_id
    ).all()

    if not entities:
        errors.append("Диаграмма не содержит сущностей")

    entity_names = set()
    entity_ids = {entity.id for entity in entities}

    for entity in entities:
        if entity.name.lower() in entity_names:
            errors.append(
                f"Повторяющаяся сущность: {entity.name}"
            )

        entity_names.add(entity.name.lower())

        attributes = db.query(Attribute).filter_by(
            entity_id=entity.id
        ).all()

        if not attributes:
            errors.append(
                f"{entity.name}: отсутствуют атрибуты"
            )

        if not any(a.is_primary_key for a in attributes):
            errors.append(
                f"{entity.name}: отсутствует первичный ключ"
            )

        attribute_names = set()

        for attribute in attributes:
            if attribute.name.lower() in attribute_names:
                errors.append(
                    f"{entity.name}: повтор атрибута "
                    f"{attribute.name}"
                )

            attribute_names.add(attribute.name.lower())

            if attribute.is_primary_key and attribute.is_nullable:
                errors.append(
                    f"{entity.name}.{attribute.name}: "
                    "первичный ключ допускает NULL"
                )

        if not any(
            r.source_entity_id == entity.id
            or r.target_entity_id == entity.id
            for r in relationships
        ):
            warnings.append(
                f"{entity.name}: сущность не имеет связей"
            )

    for relationship in relationships:
        if (
            relationship.source_entity_id not in entity_ids
            or relationship.target_entity_id not in entity_ids
        ):
            errors.append(
                f"Связь {relationship.id}: неверная сущность"
            )

        if relationship.cardinality not in (
            "1:1", "1:N", "N:1", "N:M"
        ):
            errors.append(
                f"Связь {relationship.id}: неверная кардинальность"
            )

    return {
        "diagram_id": diagram_id,
        "valid": len(errors) == 0,
        "entities_count": len(entities),
        "relationships_count": len(relationships),
        "errors": errors,
        "warnings": warnings
    }
