from sqlalchemy.exc import DatabaseError


class NotImplementedDumpfileCreationError(NotImplementedError):
    """Raised when a dumpfile cannot be created due to a lack of implementation
    coverage.
    """


class InvalidBackupPlaceError(NotADirectoryError):
    """Raised after failing to perform backup to at least one of the backup places."""


class InvalidDumpFileError(FileNotFoundError):
    """Raised when a tryng to load an invalid database backup file."""


class UnidentifiedDumpFileError(IOError):
    """Raised when cannot determine the type of dumpfile."""


class IncompatibleSchemaError(DatabaseError):
    """Raised when schema is incompatible with Cashd's database schema."""
