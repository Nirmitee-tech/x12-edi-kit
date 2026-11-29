"""Exceptions raised by x12kit."""


class X12Error(Exception):
    """Base class for every x12kit error."""


class ParseError(X12Error):
    """The text is not a readable X12 interchange."""


class EnvelopeError(ParseError):
    """ISA, GS or ST envelopes do not open, close or count correctly."""


class ValidationError(X12Error):
    """A transaction set is readable but breaks a rule for that set."""


class PluginError(X12Error):
    """A plugin is missing, duplicated or does not follow its protocol."""


class SecurityError(X12Error):
    """A transport message failed a signing or encryption rule."""
