
from models import Entity, Attribute, Relationship


def generate_sql(db, diagram_id):
    entities = db.query(Entity).filter_by(
        diagram_id=diagram_id
    ).all()

    relationships = db.query(Relationship).filter_by(
        diagram_id=diagram_id
    ).all()

    entity_map = {e.id: e for e in entities}
    statements = []

    def quote(name):
        return '"' + name.replace('"', '""') + '"'

    for entity in entities:
        attributes = db.query(Attribute).filter_by(
            entity_id=entity.id
        ).all()

        columns = []
        primary_keys = []

        for attr in attributes:
            column = (
                f"{quote(attr.name)} {attr.data_type}"
            )

            columns.append(column)

            if attr.is_primary_key:
                primary_keys.append(quote(attr.name))

        if primary_keys:
            columns.append(
                "PRIMARY KEY (" +
                ", ".join(primary_keys) + ")"
            )

        sql = (
            f"CREATE TABLE {quote(entity.name)} (\n"
            + ",\n".join("    " + c for c in columns)
            + "\n);"
        )

        statements.append(sql)

    for relation in relationships:
        source = entity_map.get(
            relation.source_entity_id
        )
        target = entity_map.get(
            relation.target_entity_id
        )

        if source is None or target is None:
            continue

        if relation.cardinality == "N:1":
            source, target = target, source

        elif relation.cardinality not in ("1:N", "1:1"):
            continue

        keys = db.query(Attribute).filter_by(
            entity_id=source.id,
            is_primary_key=True
        ).all()

        parent_name = source.name.lower()

        if parent_name.endswith("s"):
            parent_name = parent_name[:-1]

        foreign_keys = [
            quote(f"{parent_name}_{pk.name}")
            for pk in keys
        ]

        primary_keys = [
            quote(pk.name) for pk in keys
        ]

        if keys:
            sql = (
                f"ALTER TABLE {quote(target.name)}\n"
                f"ADD FOREIGN KEY "
                f"({', '.join(foreign_keys)})\n"
                f"REFERENCES {quote(source.name)} "
                f"({', '.join(primary_keys)});"
            )

            statements.append(sql)

            if relation.cardinality == "1:1":
                statements.append(
                    f"ALTER TABLE {quote(target.name)} "
                    f"ADD UNIQUE "
                    f"({', '.join(foreign_keys)});"
                )

    return "\n\n".join(statements)
