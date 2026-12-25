class ConnectorError(RuntimeError):
    """A connector failure that must remain visible in the run manifest."""

    def __init__(self, code: str, message: str, *, request_urls: list[str] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.request_urls = request_urls or []
