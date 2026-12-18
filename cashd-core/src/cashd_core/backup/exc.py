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


class IncompatibleSchemaError(TypeError):
    """Raised when schema is incompatible with Cashd's database schema."""


class DumpfileDialectError(InvalidDumpFileError):
    """Raised when a dumpfile belongs to a different database than the one in use."""


class DatabaseBusyError(TimeoutError):
    """Raised when the database stayed locked for longer than the allowed timeout."""


class UnsupportedDatabaseError(NotImplementedDumpfileCreationError):
    """Raised when there is no backup implementation for the engine's database."""
