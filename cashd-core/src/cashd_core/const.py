import subprocess
from pathlib import Path
from sys import platform
from typing import TYPE_CHECKING

from cashd_core.data import DB
from cashd_core.conf import ConfigRepo
from cashd_core.backup import get_backup


if TYPE_CHECKING:
    from cashd_core.backup import BackupProtocol, get_backup
    from cashd_core.conf import ConfigRepo


class CashdEnv:
    """Serves all core functionality."""


    MAIN_WINDOW_SIZE = (660, 560)
    NA_VALUE = "N/D"
    MAX_ALLOWED_VALUE = 99999999
    CONTENT_WIDTH = 560
    FORM_WIDTH = 395

    ESTADOS = (
        "AC",
        "AL",
        "AP",
        "AM",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MT",
        "MS",
        "MG",
        "PA",
        "PB",
        "PR",
        "PE",
        "PI",
        "RJ",
        "RN",
        "RS",
        "RO",
        "RR",
        "SC",
        "SP",
        "SE",
        "TO",
    )

    DDD = (
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,  # São Paulo
        21,
        22,
        24,  # Rio de Janeiro
        27,
        28,  # Espírito Santo
        31,
        32,
        33,
        34,
        35,
        37,
        38,  # Minas Gerais
        41,
        42,
        43,
        44,
        45,
        46,  # Paraná
        47,
        48,
        49,  # Santa Catarina
        51,
        53,
        54,
        55,  # Rio Grande do Sul
        61,  # Distrito Federal e entorno
        62,
        64,  # Goiás
        63,  # Tocantins
        65,
        66,  # Mato Grosso
        67,  # Mato Grosso do Sul
        68,  # Acre
        69,  # Rondônia
        71,
        73,
        74,
        75,
        77,  # Bahia
        79,  # Sergipe
        81,
        87,  # Pernambuco
        82,  # Alagoas
        83,  # Paraíba
        84,  # Rio Grande do Norte
        85,
        88,  # Ceará
        86,
        89,  # Piauí
        91,
        93,
        94,  # Pará
        92,
        97,  # Amazonas
        95,  # Roraima
        96,  # Amapá
        98,
        99,  # Maranhão
    )

    def __init__(
        self,
        db_url: str | None = None,
        cashd_dir: Path | None = None,
        config_dir: Path | None = None,
        log_dir: Path | None = None,
    ):
        self._db_url = db_url
        self._db = DB(self.db_url)
        self._cfg = ConfigRepo(self.config_dir, self.log_dir)
        self._bkp = get_backup(
            engine=self.db.engine,
            cfg=self.cfg,
            metadata=self.db.metadata,
            backup_dir=self.backup_dir,
            stash_dir=self.data_dir,
            timeout=5.0,
        )
        self._cashd_dir = cashd_dir
        self._config_dir = config_dir
        self._log_dir = log_dir
        self.ensure_dirs()

    @property
    def db(self) -> DB:
        return self._db

    @db.setter
    def db(self, value: str):
        raise Warning("`db` and `db_url` should not be set directly, use `change_db`.")

    @property
    def db_url(self) -> str:
        if self._db_url is None:
            return f"sqlite:///{self.db_file}"
        return self._db_url

    @db_url.setter
    def db_url(self, value: str):
        raise Warning("`db` and `db_url` should not be set directly, use `change_db`.")

    @property
    def cfg(self) -> ConfigRepo:
        return self._cfg

    @property
    def bkp(self) -> BackupProtocol:
        return self._bkp

    @property
    def cashd_dir(self) -> Path:
        if self._cashd_dir is not None:
            return self._cashd_dir
        if platform == "win32":
            return Path.home() / "AppData" / "Local" / "Cashd"
        else:
            return Path.home() / ".local" / "share" / "Cashd"

    @cashd_dir.setter
    def cashd_dir(self, value: Path | None):
        self._cashd_dir = value

    @property
    def config_dir(self) -> Path:
        if self._config_dir is not None:
            return self._config_dir
        if platform == "win32":
            return self.cashd_dir / "configs"
        else:
            return Path.home() / ".config" / "Cashd"

    @config_dir.setter
    def config_dir(self, value: Path | None):
        self._config_dir = value
        self.cfg.config_dir = self.config_dir

    @property
    def log_dir(self) -> Path:
        if self._log_dir is not None:
            return self._log_dir
        if platform == "win32":
            return self.cashd_dir / "logs"
        else:
            return Path.home() / ".local" / "state" / "Cashd" / "logs"

    @log_dir.setter
    def log_dir(self, value: Path | None):
        self._log_dir = value
        self.cfg.log_dir = self.log_dir

    @property
    def backup_log_file(self) -> Path:
        return self.log_dir / "backup.log"

    @property
    def data_dir(self) -> Path:
        return self.cashd_dir / "data"

    @property
    def db_file(self) -> Path:
        return self.data_dir / "database.db"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backup"

    @property
    def documents_dir(self) -> Path:
        return self.cashd_dir / "documents"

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
        self.db.url = url # also uptades db engine
        self._url = url
        self._bkp = get_backup(
            engine=self.db.engine,
            cfg=self.cfg,
            metadata=self.db.metadata,
            backup_dir=self.backup_dir,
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
                raise Warning(f"Not capable of detecting {platform=} dark mode.")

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
        result = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
            capture_output=True,
            text=True,
            check=False,
        )
        return "dark" in result.stdout.lower()
