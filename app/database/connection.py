import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.db_models import Base

# Pull the database URL from the environment (set by Azure later)
# Fallback to local SQLite if the variable isn't found
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./helpdesk.db")

# If using SQLAlchemy with Postgres, the prefix is 'postgresql://' 
# Sometimes environments provide 'postgres://', which SQLAlchemy no longer accepts.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# This creates the tables if they don't exist. 
def init_db():
    Base.metadata.create_all(bind=engine)