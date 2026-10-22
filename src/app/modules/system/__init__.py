"""The system module: health, status and user settings of the program itself (core, BLK-01).

Public interface (ARC-04): other modules, the catalog and the entry points use only these names.
"""

from app.modules.system.application.ports.data_dump import DataDumper  # aquarium:block user-db
from app.modules.system.application.ports.probes import HealthProbe, VolumeProbe
from app.modules.system.application.ports.settings_repository import SettingsRepository
from app.modules.system.application.use_cases.check_health import CheckHealth
from app.modules.system.application.use_cases.dump_data import DumpData  # aquarium:block user-db
from app.modules.system.application.use_cases.manage_settings import ManageSettings
from app.modules.system.application.use_cases.show_status import ShowStatus
from app.modules.system.domain.dump import DumpedTable, DumpReport  # aquarium:block user-db
from app.modules.system.domain.health import CheckResult, HealthReport
from app.modules.system.domain.setting import SettingEntry, SettingsView
from app.modules.system.domain.status import StatusReport, VolumeStatus

__all__ = [
    "CheckHealth",
    "CheckResult",
    "DataDumper",  # aquarium:block user-db
    "DumpData",  # aquarium:block user-db
    "DumpReport",  # aquarium:block user-db
    "DumpedTable",  # aquarium:block user-db
    "HealthProbe",
    "HealthReport",
    "ManageSettings",
    "SettingEntry",
    "SettingsRepository",
    "SettingsView",
    "ShowStatus",
    "StatusReport",
    "VolumeProbe",
    "VolumeStatus",
]
