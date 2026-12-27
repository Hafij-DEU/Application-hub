"""Preferences > Appearance: this app's whole look, usable without Reefora
Settings. Every row changes ~/.config/harbor/glass-apphub, the one saved
choice Reefora Settings edits too, so both always show the same thing."""

from gi.repository import Adw, Gdk, Gtk

from . import planner_glass as pg

EFFECTS = (("STRONG", "Strong"), ("SOFT", "Soft"))
STYLES = (("CALM", "Calm glass"), ("COLOURFUL", "Colourful"))
COLOURS = {"AURORA": "Aurora (pink, violet, sky)", "SUNSET": "Sunset (orange, pink, violet)",
           "OCEAN": "Ocean (cyan, blue, indigo)", "CANDY": "Candy (pink, lilac, mint)",
           "FOREST": "Forest (green, teal, sky)", "BLUSH": "Blush (pink, rose, peach)",
           "ACCENT": "System accent colour", "CUSTOM": "Custom colour"}


class LookOptions:
    """The rows; `group` goes on a preferences page. Call sync() when the look
    changed somewhere else (Reefora Settings)."""

    def __init__(self, look):
        self.look = look
        self._syncing = False
        self.group = Adw.PreferencesGroup(
            title="Appearance",
            description="The look of this app. Reefora Settings › Personalisation can change it too.")
        self.choice = self._combo("Look", pg.CHOICES, look.set_choice)
        self.effect = self._combo("Glass effect", EFFECTS, lambda v: look.set_own("effect", v))
        self.style = self._combo("Lumina Glass look", STYLES, lambda v: look.set_own("lumina", v))
        self.colours = self._combo("Colours", tuple((k, COLOURS[k]) for k in pg.LUMINA_COLOURS),
                                   lambda v: look.set_own("lumina-colours", v))
        self.custom = Adw.ActionRow(title="Custom colour", subtitle="The colours sweep around this one")
        self.pick = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
        self.pick.connect("notify::rgba", self._picked)
        self.custom.add_suffix(self.pick)
        self.group.add(self.custom)
        self.strength = self._scale("Colour intensity", "", 20, "lumina-intensity")
        self.opacity = self._scale("Opacity", "Below 100 the window lets the desktop through", 35, "opacity")
        self.sync()

    def _combo(self, title, items, save):
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new([label for _, label in items]))
        row.keys = [key for key, _ in items]

        def changed(r, _p):
            if not self._syncing:
                save(r.keys[r.get_selected()])
                self.sync()
        row.connect("notify::selected", changed)
        self.group.add(row)
        return row

    def _scale(self, title, subtitle, low, key):
        row = Adw.ActionRow(title=title, subtitle=subtitle)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, 100, 5)
        scale.set_size_request(180, -1)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.LEFT)
        scale.connect("value-changed",
                      lambda s: self._syncing or self.look.set_own(key, int(s.get_value())))
        row.add_suffix(scale)
        row.scale = scale
        self.group.add(row)
        return row

    def _picked(self, button, _p):
        if not self._syncing:
            c = button.get_rgba()
            self.look.set_own("lumina-colour", "#%02x%02x%02x" % tuple(
                round(v * 255) for v in (c.red, c.green, c.blue)))

    def sync(self):
        """Show the saved values, and only the rows that change something."""
        spec = self.look.spec
        self._syncing = True
        try:
            for row, value in ((self.choice, self.look.choice()), (self.effect, spec["effect"]),
                               (self.style, spec["lumina"]), (self.colours, spec["lumina-colours"])):
                if value in row.keys:
                    row.set_selected(row.keys.index(value))
            rgba = Gdk.RGBA()
            rgba.parse(spec["lumina-colour"])
            self.pick.set_rgba(rgba)
            self.strength.scale.set_value(spec["lumina-intensity"])
            self.opacity.scale.set_value(spec["opacity"])
        finally:
            self._syncing = False
        own = self.look.choice() == "planner"
        colourful = own and spec["lumina"] == "COLOURFUL"
        for row, shown in ((self.effect, own), (self.style, own), (self.opacity, own),
                           (self.colours, colourful), (self.strength, colourful),
                           (self.custom, colourful and spec["lumina-colours"] == "CUSTOM")):
            row.set_visible(shown)
