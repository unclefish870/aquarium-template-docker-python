"""The system module: health, status and settings of the program itself (core, BLK-01).

Public interface (ARC-04): other modules, the catalog and the entry points use only these names.
"""

from app.modules.system.application.ports.activity import ActivityStore, JobHistory, JobLoad
from app.modules.system.application.ports.audit_trail import AuditTrail
from app.modules.system.application.ports.event_log import EventLog

# aquarium:begin block external-db
from app.modules.system.application.ports.external_schema import ExternalSchema

# aquarium:end block external-db
from app.modules.system.application.ports.metric_reader import MetricReader
from app.modules.system.application.ports.probes import (
    ConnectionListProbe,
    ConnectionProbe,
    HealthProbe,
    ServerProbe,
    VolumeProbe,
)
from app.modules.system.application.ports.settings_repository import SettingsRepository
from app.modules.system.application.ports.settings_transfer import (
    AccountDocuments,
    DocumentText,
    PreferenceFiles,
    SettingsDocuments,
    SettingsTransfer,
)
from app.modules.system.application.ports.tool_directory import DirectoryProbe, DirectoryStore
from app.modules.system.application.use_cases.activity import RecordActivity, ShowActivity
from app.modules.system.application.use_cases.check_health import CheckHealth
from app.modules.system.application.use_cases.manage_settings import ManageSettings

# aquarium:begin block external-db
from app.modules.system.application.use_cases.migrate_external import MigrateExternal

# aquarium:end block external-db
from app.modules.system.application.use_cases.show_audit import ShowAudit
from app.modules.system.application.use_cases.show_events import ShowError, ShowEvents
from app.modules.system.application.use_cases.show_metrics import ShowMetrics
from app.modules.system.application.use_cases.show_status import ShowStatus
from app.modules.system.application.use_cases.tool_directory import (
    RecordToolDirectory,
    RequireTools,
)
from app.modules.system.application.use_cases.transfer_settings import (
    ExportPreferences,
    ExportSettings,
    ImportPreferences,
    ImportSettings,
)
from app.modules.system.domain.activity import (
    ActivityList,
    ActivitySample,
    JobHour,
    LastDay,
    Measurement,
)
from app.modules.system.domain.audit import AuditList, AuditRecord, AuditWay
from app.modules.system.domain.events import (
    ErrorDetails,
    EventEntry,
    EventLevel,
    EventList,
    EventValue,
)
from app.modules.system.domain.external_db import (  # aquarium:block external-db
    ExternalMigrationReport,  # aquarium:block external-db
    MigrationStep,  # aquarium:block external-db
)  # aquarium:block external-db
from app.modules.system.domain.health import CheckResult, HealthReport
from app.modules.system.domain.metrics import MetricList, MetricName, MetricSeries
from app.modules.system.domain.setting import (
    ChangedValue,
    PreferencesExport,
    SettingEntry,
    SettingsExport,
    SettingsImport,
    SettingsView,
    SkippedValue,
    StoredValue,
)
from app.modules.system.domain.status import (
    CleanupDue,
    ConnectionStatus,
    DataPart,
    ServerStatus,
    StatusReport,
    VolumeStatus,
)
from app.modules.system.domain.tool_directory import (
    SystemProfile,
    ToolDirectory,
    ToolEntry,
    ToolState,
    ToolUnusableError,
)

__all__ = [
    "AccountDocuments",
    "ActivityList",
    "ActivitySample",
    "ActivityStore",
    "AuditList",
    "AuditRecord",
    "AuditTrail",
    "AuditWay",
    "ChangedValue",
    "CheckHealth",
    "CheckResult",
    "CleanupDue",
    "ConnectionListProbe",
    "ConnectionProbe",
    "ConnectionStatus",
    "DataPart",
    "DirectoryProbe",
    "DirectoryStore",
    "DocumentText",
    "ErrorDetails",
    "EventEntry",
    "EventLevel",
    "EventList",
    "EventLog",
    "EventValue",
    "ExportPreferences",
    "ExportSettings",
    "ExternalMigrationReport",  # aquarium:block external-db
    "ExternalSchema",  # aquarium:block external-db
    "HealthProbe",
    "HealthReport",
    "ImportPreferences",
    "ImportSettings",
    "JobHistory",
    "JobHour",
    "JobLoad",
    "LastDay",
    "ManageSettings",
    "Measurement",
    "MetricList",
    "MetricName",
    "MetricReader",
    "MetricSeries",
    "MigrateExternal",  # aquarium:block external-db
    "MigrationStep",  # aquarium:block external-db
    "PreferenceFiles",
    "PreferencesExport",
    "RecordActivity",
    "RecordToolDirectory",
    "RequireTools",
    "ServerProbe",
    "ServerStatus",
    "SettingEntry",
    "SettingsDocuments",
    "SettingsExport",
    "SettingsImport",
    "SettingsRepository",
    "SettingsTransfer",
    "SettingsView",
    "ShowActivity",
    "ShowAudit",
    "ShowError",
    "ShowEvents",
    "ShowMetrics",
    "ShowStatus",
    "SkippedValue",
    "StatusReport",
    "StoredValue",
    "SystemProfile",
    "ToolDirectory",
    "ToolEntry",
    "ToolState",
    "ToolUnusableError",
    "VolumeProbe",
    "VolumeStatus",
]
