class AppError(Exception):
    """An error the client can act on. `code` is stable; `message` is for people."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message

    def __reduce__(self):  # survives the trip back from the PDF worker process
        return AppError, (self.status, self.code, self.message)


def not_found(what: str) -> AppError:
    return AppError(404, "NOT_FOUND", f"{what} was not found.")
