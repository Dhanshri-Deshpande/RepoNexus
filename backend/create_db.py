import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

try:
    conn = psycopg2.connect(
        dbname='postgres',
        user='postgres',
        password='DhanuD@123',
        host='localhost',
        port='5432'
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cursor = conn.cursor()
    cursor.execute(\"SELECT 1 FROM pg_catalog.pg_database WHERE datname = 'digital_twin'\")
    if not cursor.fetchone():
        cursor.execute('CREATE DATABASE digital_twin')
        print('Database created successfully!')
    else:
        print('Database already exists.')
    cursor.close()
    conn.close()
except Exception as e:
    print('Error:', e)
