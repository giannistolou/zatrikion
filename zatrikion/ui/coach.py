"""A button that asks the person's Claude Code or Codex for advice."""

from gi.repository import Adw, Gtk

from ..core import coach
from ..i18n import _
from .util import run_async
from .widgets import button, label


class CoachBox(Gtk.Box):
    def __init__(self, window, title, make_prompt):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.window = window
        self._make_prompt = make_prompt
        self._title = title
        self._request = None
        self._button = button(title, self._toggle, "pill")
        self._text = label("", "card", "padded", selectable=True,
                           visible=False)
        self._note = label("", "dimmed", "caption", visible=False)
        for widget in (self._button, self._text, self._note):
            self.append(widget)

    def reset(self):
        self.stop()
        self._text.set_visible(False)
        self._note.set_visible(False)

    def stop(self):
        if self._request:
            self._request.cancel()
            self._request = None
        self._button.set_label(self._title)

    def _toggle(self):
        if self._request:
            self.reset()
            return
        tool = self.window.coach_tool()
        if not tool or not self.window.engine_allowed():
            return
        if tool in self.window.settings["coach_allowed"]:
            self._ask(tool)
            return
        name, company = coach.TOOLS[tool], coach.COMPANIES[tool]
        dialog = Adw.AlertDialog(
            heading=_("Send this to {company}?").format(company=company),
            body=_("Your mistake counts, weak openings or the position go to "
                   "{company} through your own {name} account, and count against "
                   "your plan. Usernames are not sent.").format(company=company,
                                                                name=name))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("send", _("Send"))
        dialog.set_response_appearance("send", Adw.ResponseAppearance.SUGGESTED)

        def answered(_dialog, response):
            if response == "send":
                allowed = self.window.settings["coach_allowed"]
                self.window.settings["coach_allowed"] = allowed + [tool]
                self._ask(tool)

        dialog.connect("response", answered)
        dialog.present(self.window)

    def _ask(self, tool):
        request = self._request = coach.Request(
            tool, self._make_prompt(),
            # Translators: the English name of your language, e.g. "Greek"
            _("English"))
        self._button.set_label(_("Stop"))
        self._text.set_visible(True)
        self._text.set_label(_("Asking {name}").format(name=coach.TOOLS[tool]))
        self._note.set_visible(False)

        def done(answer):
            if self._request is not request:
                return
            self._request = None
            self._button.set_label(self._title)
            self._text.set_label(answer)
            self._note.set_label(_("Written by {name}. It can be wrong; trust the "
                                   "engine's moves.").format(name=coach.TOOLS[tool]))
            self._note.set_visible(True)

        def failed(error):
            if self._request is request:
                self._request = None
                self._button.set_label(self._title)
                self._text.set_label(str(error))

        run_async(request.run, done, failed)
