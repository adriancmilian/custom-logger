from dataclasses import dataclass

from azure.identity import DefaultAzureCredential


@dataclass
class AzureEventHubConfig:
    """Configuration for Azure Event Hub connection."""

    eventhub_name: str
    app_id: str
    application: str
    environment: str
    stack_name: str
    eventhub_namespace: str | None = None
    credential: DefaultAzureCredential | None = None
    conn_string: str | None = None

    @property
    def eventhub_fqdn(self) -> str | None:
        """Construct and return the fully qualified domain name for the Event Hub."""
        if self.eventhub_namespace is None:
            return None
        return f"{self.eventhub_namespace}.servicebus.windows.net"
