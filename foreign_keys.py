
from models import Entity, Attribute, Relationship


def check_foreign_keys(db, diagram_id):
    errors = []

    entities = db.query(Entity).filter_by(
        diagram_id=diagram_id
    ).all()

    relationships = db.query(Relationship).filter_by(
        diagram_id=diagram_id
    ).all()

    entity_map = {e.id: e for e in entities}

    def check_reference(parent, child):
        parent_keys = db.query(Attribute).filter_by(
            entity_id=parent.id,
            is_primary_key=True
        ).all()

        child_keys = db.query(Attribute).filter_by(
            entity_id=child.id,
            is_foreign_key=True
        ).all()

        parent_name = parent.name.lower()

        if parent_name.endswith("s"):
            parent_name = parent_name[:-1]

        for pk in parent_keys:
            expected_name = f"{parent_name}_{pk.name}"

            matches = [
                fk for fk in child_keys
                if fk.name.lower() == expected_name.lower()
                and fk.data_type.upper() == pk.data_type.upper()
            ]

            if not matches:
                errors.append(
                    f"{child.name}: отсутствует корректный "
                    f"внешний ключ {expected_name}"
                )

    for relation in relationships:
        source = entity_map.get(relation.source_entity_id)
        target = entity_map.get(relation.target_entity_id)

        if source is None or target is None:
            continue

        if relation.cardinality in ("1:N", "1:1"):
            check_reference(source, target)

        elif relation.cardinality == "N:1":
            check_reference(target, source)

        elif relation.cardinality == "N:M":
            errors.append(
                "Для связи N:M необходима промежуточная сущность"
            )

    return errors
