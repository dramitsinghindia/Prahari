"""Prahari Plugin SDK for Python."""

from .plugin import PrahariPlugin, PluginManifest, PluginContext, PluginResult
from .enricher import EnricherPlugin, EnrichmentRequest, EnrichmentResult
from .action import ActionPlugin, ActionRequest, ActionResult
from .connector import ConnectorPlugin, ConnectorConfig
from .decorators import enricher, action, connector
from .registry import PluginRegistry
from .client import PrahariClient, PrahariClientError
from .loader import load_manifest, load_plugin_from_directory, PluginLoadError

__version__ = "25.2.0"

__all__ = [
    # Core
    "PrahariPlugin",
    "PluginManifest",
    "PluginContext",
    "PluginResult",
    # Enricher
    "EnricherPlugin",
    "EnrichmentRequest",
    "EnrichmentResult",
    # Action
    "ActionPlugin",
    "ActionRequest",
    "ActionResult",
    # Connector
    "ConnectorPlugin",
    "ConnectorConfig",
    # Decorators
    "enricher",
    "action",
    "connector",
    # Registry
    "PluginRegistry",
    # Client
    "PrahariClient",
    "PrahariClientError",
    # Loader
    "load_manifest",
    "load_plugin_from_directory",
    "PluginLoadError",
]
