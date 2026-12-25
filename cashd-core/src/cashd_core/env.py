from multiprocessing import Value
import subprocess
from pathlib import Path
from sys import platform

from cashd_core.backup import BackupProtocol, get_backup
from cashd_core.conf import (
    BackupOnTransaction,
    ConfigRepo,
    TransactionsPerBackup,
    TransactionsToBackup,
)
from cashd_core.data import DB, CustomerRepo, TransactionRepo
from cashd_core.data.table import Transaction
from cashd_core.fmt import FmtCurrency


class CashdEnv:
    """Serves all core functionality."""

    if platform == "win32":
        DEFAULT_HOME = Path.home() / "AppData" / "Local" / "Cashd"
    else:
        DEFAULT_HOME = Path.home() / ".local" / "share" / "Cashd"

    def __init__(
        self,
        db_url: str | None = None,
        cashd_dir: Path | None = None,
        config_dir: Path | None = None,
        log_dir: Path | None = None,
    ):
        self._db_url = db_url
        self._cashd_dir = cashd_dir
        self._config_dir = config_dir
        self._log_dir = log_dir
        self.ensure_dirs()

        self._db = DB(self.db_url)
        self._cfg = ConfigRepo(self.config_dir, self.log_dir)
        self._bkp = get_backup(
            engine=self.db.engine,
            cfg=self.cfg,
            metadata=self.db.metadata,
            backup_dir=self.backup_dir,
            stash_dir=self.data_dir,
            log_dir=self.log_dir,
            timeout=5.0,
        )

    @property
    def db(self) -> DB:
        """Database handler currently in use, should be updated via :attr:`change_db`."""
        return self._db

    @property
    def db_url(self) -> str:
        """Url of the database in use, should be updated via :attr:`change_db`."""
        if self._db_url is None:
            return f"sqlite:///{self.db_file}"
        return self._db_url

    @property
    def cfg(self) -> ConfigRepo:
        return self._cfg

    @property
    def bkp(self) -> BackupProtocol:
        return self._bkp

    @property
    def cashd_dir(self) -> Path:
        """Root directory of Cashd files."""
        if self._cashd_dir is not None:
            return self._cashd_dir
        return self.DEFAULT_HOME

    @property
    def config_dir(self) -> Path:
        """Directory where Cashd configuration is written."""
        if self._config_dir is not None:
            return self._config_dir
        if (self.cashd_dir != self.DEFAULT_HOME) or (platform == "win32"):
            return self.cashd_dir / "configs"
        else:
            return Path.home() / ".config" / "Cashd"

    @config_dir.setter
    def config_dir(self, value: Path | None):
        self._config_dir = value
        self.cfg.set_dir(self.config_dir)

    @property
    def log_dir(self) -> Path:
        """Directory where Cashd logs are written."""
        if self._log_dir is not None:
            return self._log_dir
        if (self.cashd_dir != self.DEFAULT_HOME) or (platform == "win32"):
            return self.cashd_dir / "logs"
        else:
            return Path.home() / ".local" / "state" / "Cashd" / "logs"

    @log_dir.setter
    def log_dir(self, value: Path | None):
        self._log_dir = value
        self.cfg.log.set_dir(self.log_dir)
        self.bkp.log.set_dir(self.log_dir)

    @property
    def data_dir(self) -> Path:
        """Directory of Cashd data files."""
        return self.cashd_dir / "data"

    @property
    def db_file(self) -> Path:
        """If using a file based database, this is the path to the file."""
        return self.data_dir / "database.db"

    @property
    def backup_dir(self) -> Path:
        """Default place for backups dumps, not user defined, but added to the
        "`backup_places`" defined by the user.
        """
        return self.data_dir / "backup"

    @property
    def documents_dir(self) -> Path:
        """Directory of documents emmited by Cashd."""
        return self.cashd_dir / "documents"

    @property
    def customers(self) -> CustomerRepo:
        return CustomerRepo(engine=self.db.engine)

    @property
    def transactions(self) -> TransactionRepo:
        return TransactionRepo(
            engine=self.db.engine,
            before_add=self._validate_transaction,
            after_add=self._backup_on_transaction,
        )

    def _backup_on_transaction(self, obj: Transaction):
        bkp_on_transac = self.cfg.get(BackupOnTransaction)
        remaining = self.cfg.get(TransactionsToBackup)
        if bkp_on_transac and (remaining > 0):
            self.cfg.set(TransactionsToBackup, remaining - 1)
            return
        if bkp_on_transac and (remaining <= 1):
            try:
                self.bkp.create(force=True)
            except BaseException:
                self.bkp.log.exception("Backup on transaction returned errors.")
            default = self.cfg.get(TransactionsPerBackup)
            self.cfg.set(TransactionsToBackup, default)

    def _validate_transaction(self, obj: Transaction):
        fmt = FmtCurrency(cents=obj.Valor or 0)
        if not fmt.is_valid():
            raise ValueError(fmt.invalid_reason)

    def ensure_dirs(self):
        for dir in [
            self.cashd_dir,
            self.config_dir,
            self.log_dir,
            self.data_dir,
            self.documents_dir,
            self.backup_dir,
        ]:
            dir.mkdir(exist_ok=True, parents=True)

    def change_db(self, url: str):
        self.db.change_database(url)
        self._db_url = url
        self._bkp = get_backup(
            engine=self.db.engine,
            cfg=self.cfg,
            metadata=self.db.metadata,
            backup_dir=self.backup_dir,
            log_dir=self.log_dir,
            stash_dir=self.data_dir,
            timeout=5.0,
        )

    def sys_dark_mode(self) -> bool:
        """Detects if dark mode is currently enabled in the OS.

        :returns: `True` if dark mode is enabled, `False` otherwise.
        """
        match platform:
            case "linux":
                return self._linux_dark_mode()
            case "win32":
                return self._windows_dark_mode()
            case _:
                return False

    @staticmethod
    def _windows_dark_mode() -> bool:
        """Dectects if dark mode is enabled in a Windows system."""
        # stackoverflow.com/a/65349866
        # github.com/albertosottile/darkdetect/blob/master/darkdetect/_windows_detect.py
        try:
            import winreg
        except ImportError:
            return False
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            subkey = winreg.QueryValueEx(key=key, name="AppsUseLightTheme")[0]
            # subkey value is 1 when the system is using light mode
            return subkey == 0
        except FileNotFoundError:
            # assume light mode when key is not found
            return False

    @staticmethod
    def _linux_dark_mode() -> bool:
        """Detects if dark mode is enabled in a GTK3/4 based GNU/Linux system.
        Will depend on `gsettings` being installed in the system to work properly.
        """
        try:
            result = subprocess.run(
                ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError:
            return False
        return "dark" in result.stdout.lower()
