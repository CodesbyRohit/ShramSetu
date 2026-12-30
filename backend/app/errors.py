class AppError(Exception):
    """An expected failure. `code` is stable: the frontend maps it to Hindi/Marathi text."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
