import threading

from gi.repository import GLib


def on_main(function, *args):
    """Call function on the GTK thread, once."""
    GLib.idle_add(lambda: function(*args) and False)


def run_async(work, done=None, failed=None):
    """Run work() on a thread, then report back on the GTK thread."""
    def target():
        try:
            result = work()
        except Exception as error:  # shown to the person, never swallowed
            if failed:
                on_main(failed, error)
            else:
                raise
        else:
            if done:
                on_main(done, result)

    threading.Thread(target=target, daemon=True).start()
