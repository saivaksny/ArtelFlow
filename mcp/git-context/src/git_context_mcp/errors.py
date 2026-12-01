class AgentContextError(Exception):
    """Base error for context assembly failures."""


class ConfigurationError(AgentContextError):
    """Raised when prototype configuration is invalid."""


class AiContextParseError(AgentContextError):
    """Raised when AI_CONTEXT cannot be extracted or parsed."""


class TaskNotFoundError(AgentContextError):
    """Raised when a Tracker task cannot be found."""


class GitTaskError(AgentContextError):
    """Raised when a git-backed task file or board layout is invalid."""
