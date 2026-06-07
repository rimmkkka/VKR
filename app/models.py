#models.py

import urllib.parse
from sqlmodel import SQLModel, create_engine
from . import db_models  # noqa: F401

odbc_str = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=LAPTOP-MMG2L106\\MSSQLSERVER01;"
    "DATABASE=syncplay_db;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

DATABASE_URL = "mssql+pyodbc:///?odbc_connect=" + urllib.parse.quote_plus(odbc_str)

engine = create_engine(DATABASE_URL, echo=True)

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)