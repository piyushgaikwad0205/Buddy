class MutationConflictError(ValueError):
    def __init__(self, expected_version: int, current_version: int) -> None:
        self.expected_version = expected_version
        self.current_version = current_version
        super().__init__(
            f"Mutation version conflict: expected {expected_version}, "
            f"current version is {current_version}."
        )
