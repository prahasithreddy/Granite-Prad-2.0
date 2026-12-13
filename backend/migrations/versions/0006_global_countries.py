"""Allow any ISO-3166 2-letter country code for buyers."""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    conn.exec_driver_sql("PRAGMA foreign_keys = OFF")
    conn.exec_driver_sql("""
    CREATE TABLE buyers_new (
        id VARCHAR NOT NULL,
        source_record_id VARCHAR,
        name VARCHAR NOT NULL,
        country VARCHAR NOT NULL,
        website VARCHAR,
        domain VARCHAR,
        description VARCHAR NOT NULL,
        buyer_category VARCHAR NOT NULL,
        activity_status VARCHAR NOT NULL,
        priority VARCHAR NOT NULL,
        quality_score INTEGER NOT NULL,
        verification_state VARCHAR NOT NULL,
        created_at VARCHAR NOT NULL,
        updated_at VARCHAR NOT NULL,
        address VARCHAR DEFAULT '' NOT NULL,
        PRIMARY KEY (id),
        CHECK (length(country) = 2),
        CHECK (priority IN ('A','B','C','D')),
        CHECK (quality_score >= 0 AND quality_score <= 100),
        UNIQUE (source_record_id),
        FOREIGN KEY(source_record_id) REFERENCES raw_source_records (id)
    )
    """)
    conn.exec_driver_sql("INSERT INTO buyers_new SELECT * FROM buyers")
    conn.exec_driver_sql("DROP TABLE buyers")
    conn.exec_driver_sql("ALTER TABLE buyers_new RENAME TO buyers")
    conn.exec_driver_sql("CREATE INDEX ix_buyers_name ON buyers (name)")
    conn.exec_driver_sql("CREATE INDEX ix_buyers_country ON buyers (country)")
    conn.exec_driver_sql("CREATE INDEX ix_buyers_domain ON buyers (domain)")
    conn.exec_driver_sql("CREATE INDEX ix_buyers_priority ON buyers (priority)")
    conn.exec_driver_sql("PRAGMA foreign_keys = ON")


def downgrade():
    conn = op.get_bind()
    conn.exec_driver_sql("PRAGMA foreign_keys = OFF")
    conn.exec_driver_sql("""
    CREATE TABLE buyers_old (
        id VARCHAR NOT NULL,
        source_record_id VARCHAR,
        name VARCHAR NOT NULL,
        country VARCHAR NOT NULL,
        website VARCHAR,
        domain VARCHAR,
        description VARCHAR NOT NULL,
        buyer_category VARCHAR NOT NULL,
        activity_status VARCHAR NOT NULL,
        priority VARCHAR NOT NULL,
        quality_score INTEGER NOT NULL,
        verification_state VARCHAR NOT NULL,
        created_at VARCHAR NOT NULL,
        updated_at VARCHAR NOT NULL,
        address VARCHAR DEFAULT '' NOT NULL,
        PRIMARY KEY (id),
        CHECK (country IN ('IN','GB')),
        CHECK (priority IN ('A','B','C','D')),
        CHECK (quality_score >= 0 AND quality_score <= 100),
        UNIQUE (source_record_id),
        FOREIGN KEY(source_record_id) REFERENCES raw_source_records (id)
    )
    """)
    conn.exec_driver_sql("INSERT INTO buyers_old SELECT * FROM buyers WHERE country IN ('IN','GB')")
    conn.exec_driver_sql("DROP TABLE buyers")
    conn.exec_driver_sql("ALTER TABLE buyers_old RENAME TO buyers")
    conn.exec_driver_sql("CREATE INDEX ix_buyers_name ON buyers (name)")
    conn.exec_driver_sql("CREATE INDEX ix_buyers_country ON buyers (country)")
    conn.exec_driver_sql("CREATE INDEX ix_buyers_domain ON buyers (domain)")
    conn.exec_driver_sql("CREATE INDEX ix_buyers_priority ON buyers (priority)")
    conn.exec_driver_sql("PRAGMA foreign_keys = ON")
