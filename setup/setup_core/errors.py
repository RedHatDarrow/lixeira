"""Domain exceptions used by setup scripts."""


class InstallerError(Exception):
    """Expected, user-actionable installer failure."""


class PreflightError(InstallerError):
    """A prerequisite or safety check failed before configuration changed."""


class ConflictError(InstallerError):
    """A managed path changed outside the installer or is unsafe to touch."""


class LockBusyError(InstallerError):
    """Another instance is already operating on the same component."""


class CommandError(InstallerError):
    """A subprocess failed."""


class TransactionError(InstallerError):
    """A transaction failed, possibly requiring manual recovery."""
