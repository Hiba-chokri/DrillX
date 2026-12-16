"""Exceptions shared by readers, quality control, corrections and the server."""


class DataError(ValueError):
    """A user-facing problem with an input file or a processing request.

    ``row`` is the one-based line in the file (header = 1), ``field`` the column
    and ``stage`` the input being read (measurements, raw_spectrum, ...).
    """

    def __init__(self, message, *, row=None, field=None, stage=None):
        super().__init__(message)
        self.row, self.field, self.stage = row, field, stage

    def details(self):
        return {key: value for key, value in (("row", self.row), ("field", self.field), ("stage", self.stage))
                if value is not None}
