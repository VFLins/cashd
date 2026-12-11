from .option import BoolOption, IntOption, ListOption, TextOption
from .repo import ConfigRepo as ConfigRepo


class DefaultState(TextOption):
    """Default state displayed in the customer creation form."""

    key, default = "state", "AC"


class DefaultCity(TextOption):
    """Default city displayed in the customer creation form."""

    key, default = "city", ""


class AreaCodeNumber(IntOption):
    """Default phone area code number displayed in the customer creation form."""

    key, default = "area_code_number", 99


class RowsPerPage(IntOption):
    """Amount of entries displayed in paginated content."""

    key, default = "rows_per_page", 200


class CompanyName(TextOption):
    """Company name displayed on custom branding segments."""

    key, default = "company_name", ""


class CompanyAddress(TextOption):
    """Company address displayed on custom branding segments."""

    key, default = "company_address", ""


class CompanyContact(TextOption):
    """Company contact information displayed on custom branding segments."""

    key, default = "company_contact", ""


class BackupPlaces(ListOption):
    """Paths to the directories where the backup files should be stored."""

    file, key, default = "backup", "backup_places", []


class DBSize(IntOption):
    """DB file size (kb) on the last backup performed."""

    file, section, key, default = "backup", "scheduling", "db_size", 0


class BackupOnTransaction(BoolOption):
    """Boolean indicating if a backup should be automatically started after a certain
    amount of transactions is registered.
    """

    file, section, key, default = "backup", "scheduling", "backup_on_transaction", True


class ForceBackupOnClose(BoolOption):
    """Boolean indicating if a backup should always be performed when Cashd closes.
    By default it will only be done if the DB file size increased since the last backup.
    """

    file, section, key, default = "backup", "scheduling", "force_backup_on_close", False


class TransactionsPerBackup(IntOption):
    """If `BackupOnTransaction` is `True`, this is the mount of transactions expected
    between backups. Updating this will set `TransactionsToBackup` to the same value.
    """

    file, section, key, default = "backup", "scheduling", "transaction_per_backup", 20

    @classmethod
    def on_set(cls, repo: ConfigRepo):
        value = repo.get(TransactionsPerBackup)
        repo.set(TransactionsToBackup, value)


class TransactionsToBackup(IntOption):
    """Amount of transactions that need to be registered until the next backup. Will
    be reset to the value of `TransactionsPerBackup` when the countdown reaches 0.
    """

    file, section, key, default = "backup", "scheduling", "transaction_to_backup", 20

    @classmethod
    def on_set(cls, repo: ConfigRepo):
        if repo.get(TransactionsToBackup) == 0:
            value = repo.get(TransactionsPerBackup)
            repo.set(TransactionsToBackup, value)
