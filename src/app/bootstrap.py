"""The composition root (ARC-01): builds settings, paths, logging, adapters and use cases.

Only this module knows every part. Entry points receive the wired `Application`.
"""

import os
from collections.abc import Callable, Mapping
from pathlib import Path

from app.catalog.commands import COMMANDS
from app.entrypoints.application import Application, Session, StartOptions
from app.entrypoints.shell.shell import run_shell
from app.kernel.errors import AppError, InvocationError, SettingsError
from app.kernel.paths import AppPaths
from app.kernel.settings import LogSettings
from app.modules.example import ListFiles, ShowFile  # aquarium:block example
from app.modules.example.adapters.local_files import LocalFileStore  # aquarium:block example
from app.modules.system import CheckHealth, ManageSettings, ShowStatus
from app.modules.system.adapters.machine import LocalVolumes, SettingsFileProbe, WritableFolderProbe
from app.modules.system.adapters.xml_settings import XmlSettingsRepository
from app.platform import log
from app.platform.config import load_app_config, parse_value, resolve, valid_user_values
from app.platform.files import Document, read_yaml
from app.platform.i18n import ENGLISH, Translator, load_texts
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.system import read_program_info
from app.platform.user_settings import UserSettingsFile


class Bootstrap:
    """Wires the program for one process.

    Args:
        paths: The program paths; the container paths unless a test passes its own.
        environ: The process environment.
    """

    def __init__(
        self, paths: AppPaths | None = None, environ: Mapping[str, str] | None = None
    ) -> None:
        self._paths = paths or AppPaths.container()
        self._environ = os.environ if environ is None else environ

    def start(self, options: StartOptions) -> Application:
        """Builds the program with the global options of the call.

        Raises:
            AppError: Configuration, settings or texts cannot be loaded, or `--lang` names a
                language the program does not offer.
        """
        backend = self._paths.config / "backend"
        config = load_app_config(backend / "app_config.yaml")
        texts = load_texts(self._paths.config / "frontend" / "i18n")
        arguments = self._arguments(options)
        logging_config = read_yaml(backend / "logging.yaml")
        registry = SecretRegistry()
        # Logging starts with the defaults, so that reading the user settings can log already.
        self._configure_logging(logging_config, options, config.defaults.log, registry)
        settings_file = UserSettingsFile(self._paths.settings, self._paths.settings_default)
        stored = (settings_file.peek() or {}) if options.peek_settings else settings_file.read()
        user = valid_user_values(config, stored)
        settings = resolve(config, user=user, environ=self._environ, arguments=arguments).settings
        if not options.peek_settings:
            self._configure_logging(logging_config, options, settings.log, registry)
        paths = self._paths.with_external(settings.external_paths)
        program = read_program_info(self._paths.program / "pyproject.toml")
        repository = XmlSettingsRepository(config, settings_file, self._environ, arguments)
        volumes = LocalVolumes()
        files = LocalFileStore(paths)  # aquarium:block example
        actions: dict[str, Callable[..., object]] = {
            "set": ManageSettings(repository),
            "health": CheckHealth(
                [WritableFolderProbe("data_volume", paths.data), SettingsFileProbe(settings_file)]
            ),
            "status": ShowStatus(program, settings, paths, volumes),
            "dir_file": ListFiles(files),  # aquarium:block example
            "type_file": ShowFile(files),  # aquarium:block example
        }
        sessions: dict[str, Session] = {"shell": run_shell}
        return Application(
            program=program,
            paths=paths,
            settings=settings,
            translator=Translator(texts, settings.ui.language),
            commands=COMMANDS,
            actions=actions,
            sessions=sessions,
            config_sources=self._config_sources(config.environment, backend),
            secrets=SecretsReader(paths.secrets, self._environ, registry),
        )

    def fallback_translator(self) -> Translator | None:
        """Returns English texts for a message when the start failed, if they can be loaded."""
        try:
            return Translator(load_texts(self._paths.config / "frontend" / "i18n"), ENGLISH)
        except AppError:
            return None

    @staticmethod
    def _arguments(options: StartOptions) -> dict[str, str]:
        """Settings from the command line; `--lang` with a language not offered is a wrong call."""
        if options.language is None:
            return {}
        try:
            parse_value("ui.language", options.language)
        except SettingsError as error:
            raise InvocationError(
                "language_unknown", language=options.language, available=error.params["allowed"]
            ) from error
        return {"ui.language": options.language}

    def _configure_logging(
        self,
        config: Document,
        options: StartOptions,
        settings: LogSettings,
        registry: SecretRegistry,
    ) -> None:
        log.configure(
            config,
            console_level=options.console_level,
            settings=settings,
            folder=self._paths.logs,
            registry=registry,
        )

    def _config_sources(self, environment: Mapping[str, str], backend: Path) -> tuple[str, ...]:
        variables = [name for name in environment.values() if name in self._environ]
        return (str(backend / "app_config.yaml"), str(self._paths.settings), *variables)
