"""Keep the Lichess token in the system keyring."""

import gi

gi.require_version("Secret", "1")
from gi.repository import GLib, Secret

from .. import APP_ID
from ..i18n import _



def _schema(name):
    return Secret.Schema.new(name, Secret.SchemaFlags.NONE,
                             {"service": Secret.SchemaAttributeType.STRING})


_SCHEMA = _schema(APP_ID)
_OLD_SCHEMA = _schema("gr.brownbear.Chess")  # the app's ID before the rename
_ATTRIBUTES = {"service": "lichess"}


def load():
    try:
        token = Secret.password_lookup_sync(_SCHEMA, _ATTRIBUTES, None)
        if token:
            return token
        token = Secret.password_lookup_sync(_OLD_SCHEMA, _ATTRIBUTES, None)
    except GLib.Error:
        return None
    if token and save(token):
        _forget(_OLD_SCHEMA)
    return token


def save(token):
    """False when no keyring is available; the sign-in then lasts this session."""
    try:
        return Secret.password_store_sync(_SCHEMA, _ATTRIBUTES,
                                          Secret.COLLECTION_DEFAULT,
                                          _("Lichess sign-in"), token, None)
    except GLib.Error:
        return False


def clear():
    _forget(_SCHEMA)
    _forget(_OLD_SCHEMA)


def _forget(schema):
    try:
        Secret.password_clear_sync(schema, _ATTRIBUTES, None)
    except GLib.Error:
        pass
