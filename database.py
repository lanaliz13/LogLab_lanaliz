
from pathlib import Path
import duckdb

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = BASE_DIR / "logs.duckdb"
LOG_PATH = DATA_DIR / "ecommerce.jsonl"


def inicializar_banco():
    if not LOG_PATH.is_file():
        raise FileNotFoundError(
            f"Arquivo nao encontrado: {LOG_PATH}"
        )

    print(f"Arquivo localizado: {LOG_PATH.name}")

    with duckdb.connect(str(DB_PATH)) as con:
        con.execute("SET TimeZone = 'UTC'")

        con.execute("""
            CREATE TABLE IF NOT EXISTS logs AS
            SELECT *
            FROM read_json_auto(
                ?,
                format='newline_delimited',
                compression='none',
                sample_size=-1
            )
        """, [str(LOG_PATH)])


def consultar(sql, parametros=None):
    with duckdb.connect(
        str(DB_PATH), read_only=True
    ) as con:
        con.execute("SET TimeZone = 'UTC'")

        return con.execute(
            sql, parametros or []
        ).df()


if __name__ == "__main__":
    print("Importando logs...")

    inicializar_banco()

    print("\nBanco criado com sucesso!")

    print("\nTotal de registros:")
    print(consultar("""
        SELECT COUNT(*) AS total_logs
        FROM logs
    """))

    print("\nEstrutura dos dados:")
    print(consultar("DESCRIBE logs"))

    print("\nPeriodo dos registros:")
    print(consultar("""
        SELECT
            MIN(timestamp) AS inicio,
            MAX(timestamp) AS fim
        FROM logs
    """))

    print("\nServicos encontrados:")
    print(consultar("""
        SELECT
            service,
            COUNT(*) AS quantidade
        FROM logs
        GROUP BY service
        ORDER BY quantidade DESC
    """))
