# PyMySQL actúa como driver MySQL (no requiere compilar mysqlclient en Windows ni en EC2).
try:
    import pymysql

    pymysql.version_info = (2, 2, 1, "final", 0)  # versión mínima que exige Django 5.x
    pymysql.install_as_MySQLdb()
except ImportError:  # pragma: no cover
    pass
