from avoin_data.snowflake_loader import SnowflakeLoader, create_table_sql


class FakeCursor:
    def __init__(self):
        self.statements = []
        self.closed = False

    def execute(self, statement):
        self.statements.append(statement)

    def fetchone(self):
        return (7,)

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self):
        self.cursor_instance = FakeCursor()

    def cursor(self):
        return self.cursor_instance


def test_create_table_sql_uses_unquoted_compatible_names_and_marks_value_numeric():
    sql = create_table_sql("example", ["kunta", "value", "status"])

    assert '"KUNTA" VARCHAR' in sql
    assert '"VALUE" DOUBLE' in sql
    assert '"STATUS" VARCHAR' in sql
    assert '"_SOURCE_UPDATED" TIMESTAMP_NTZ' in sql


def test_snowflake_load_uses_stage_copy_and_match_by_column_name(tmp_path):
    path = tmp_path / "example.jsonl"
    path.write_text('{"kunta":"020","value":1500}\n', encoding="utf-8")
    connection = FakeConnection()

    count = SnowflakeLoader(connection).load_raw("example", path, ["kunta", "value"])

    assert count == 7
    statements = connection.cursor_instance.statements
    assert any(statement.startswith("PUT file://") for statement in statements)
    assert any("COPY INTO raw.example" in statement for statement in statements)
    assert any("MATCH_BY_COLUMN_NAME=CASE_INSENSITIVE" in statement for statement in statements)
    assert connection.cursor_instance.closed
