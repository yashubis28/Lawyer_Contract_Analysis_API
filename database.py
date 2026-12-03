from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel

from app.config import mysqlurl

import app.models.models  # noqa: F401 - register SQLModel table metadata


DATABASE_URL = mysqlurl or (
    "mysql+pymysql://myuser:mypassword@127.0.0.1:3307/mydatabase"
)
engine = create_engine(DATABASE_URL, echo=True)

# db connection
def get_db():
    db = Session(engine)
    try:
        yield db
    finally:
        db.close()


def init_db():
    SQLModel.metadata.create_all(bind=engine)