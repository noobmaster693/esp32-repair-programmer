class RepairError(Exception):
    """Base error; CLI maps these to a nonzero exit status."""

class DeviceError(RepairError):
    """The programmer firmware or target device reported an error."""

class TransportError(RepairError):
    """Serial/transport failure: timeout, short read, disconnect, framing."""

class SafetyError(RepairError):
    """A destructive operation was refused by a workflow guard."""

class ProfileError(RepairError):
    """Unknown profile or image/profile/range mismatch."""

class VerifyError(RepairError):
    def __init__(self, message, offset=None, expected=None, actual=None):
        super().__init__(message)
        self.offset = offset
        self.expected = expected
        self.actual = actual
