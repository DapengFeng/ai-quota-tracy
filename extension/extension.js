import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const APP = 'io.local.AiQuotaTray';
const PATH = '/io/local/AiQuotaTray';

function action(name, enabled) {
    const value = new GLib.Variant('b', enabled);
    Gio.DBus.session.call(APP, PATH, 'org.gtk.Actions', 'Activate',
        new GLib.Variant('(sava{sv})', [name, [value], {}]), null,
        Gio.DBusCallFlags.NO_AUTO_START, 1000, null, null);
}

function makePage(name, values) {
    const page = new St.BoxLayout({
        style: 'spacing: 7px; font-size: 14px; font-weight: 600;',
        x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER,
    });
    page.add_child(new St.Label({text: name, y_align: Clutter.ActorAlign.CENTER}));
    const numbers = new St.BoxLayout({
        vertical: true, y_align: Clutter.ActorAlign.CENTER,
        style: values.length === 2 ? 'font-size: 10px; spacing: 0px;' : '',
    });
    for (const text of values)
        numbers.add_child(new St.Label({text, x_align: Clutter.ActorAlign.CENTER}));
    page.add_child(numbers);
    return page;
}

// Ubuntu AppIndicators owns the menu and wheel handling. This companion only
// touches our indicator, replacing its icon with clipped animated text.
export default class QuotaSlider extends Extension {
    enable() {
        this.button = null;
        this.signal = Gio.DBus.session.signal_subscribe(APP, APP + '.Display',
            'PageChanged', PATH, null, Gio.DBusSignalFlags.NONE,
            (_bus, _from, _path, _iface, _member, data) => {
                if (!this.button || data.get_type_string() !== '(sasib)')
                    return;
                const [name, values, direction, manual] = data.deepUnpack();
                if (!['Codex', 'AGY'].includes(name) || ![1, 2].includes(values.length))
                    return;
                try {
                    this._show(name, values.map(v => v.slice(0, 10)), direction, manual);
                } catch (e) {
                    console.error('Quota animation unavailable', e);
                    this._restore();
                }
            });
        this.rightBox = Main.panel._rightBox;
        const added = GObject.signal_lookup('child-added', Clutter.Actor)
            ? 'child-added' : 'actor-added';
        this.rightBox.connectObject(added, () => this._queuePlacement(), this);
        this._attach();
        this.timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            if (!this.button)
                this._attach();
            else
                this._pinLeft();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _queuePlacement() {
        // Defer until Shell has parented the newly registered indicator.
        if (this.placementId)
            return;
        this.placementId = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this.placementId = 0;
            if (this.button)
                this._pinLeft();
            else
                this._attach();
            return GLib.SOURCE_REMOVE;
        });
    }

    _pinLeft() {
        // Reorder just our container, keeping the other tray buttons in order.
        const container = this.button?.container;
        const box = this.rightBox;
        if (!container || container.get_parent() !== box)
            return;
        const rtl = box.get_text_direction() === Clutter.TextDirection.RTL;
        const edge = rtl ? box.get_last_child() : box.get_first_child();
        if (edge !== container)
            box.set_child_at_index(container, rtl ? box.get_n_children() - 1 : 0);
    }

    _attach() {
        const entry = Object.entries(Main.panel.statusArea).find(([key, actor]) =>
            key.startsWith('appindicator-') && actor?._indicator?.id === 'ai-quota-tray');
        if (!entry)
            return;
        this.button = entry[1];
        this._pinLeft();
        this.button.connectObject('notify::hover', () => this._sync(),
            'destroy', () => {
                this.button = this.viewport = this.current = null;
                this._sync();
            }, this);
        this._sync();
        if (this.button.icon && this.button._box)
            action('native-mode', true);
    }

    _sync() {
        action('hover', Boolean(this.button?.hover));
    }

    _show(name, values, direction, manual) {
        if (!this.viewport) {
            this.viewport = new St.Widget({
                style: 'width: 96px;', y_expand: true,
                layout_manager: new Clutter.BinLayout(), clip_to_allocation: true,
            });
            this.button._box.add_child(this.viewport);
            this.button.icon.hide();
        }
        const old = this.current;
        const next = makePage(name, values);
        this.viewport.add_child(next);
        this.current = next;
        this.button.accessible_name = name + ' ' + values.join(' / ');
        if (!old)
            return;
        if (!direction) {
            old.destroy();
            return;
        }
        const delta = Math.sign(direction) * this.viewport.width;
        const duration = manual ? 240 : 680;
        const mode = manual ? Clutter.AnimationMode.EASE_OUT_CUBIC
            : Clutter.AnimationMode.EASE_IN_OUT_SINE;
        next.translation_x = delta;
        next.ease({translation_x: 0, duration, mode});
        old.ease({translation_x: -delta, duration, mode, onComplete: () => old.destroy()});
    }

    _restore() {
        action('native-mode', false);
        this.viewport?.destroy();
        this.viewport = this.current = null;
        this.button?.icon?.show();
    }

    disable() {
        this.rightBox?.disconnectObject(this);
        this.rightBox = null;
        if (this.placementId)
            GLib.source_remove(this.placementId);
        this.placementId = 0;
        if (this.timer)
            GLib.source_remove(this.timer);
        this.timer = 0;
        Gio.DBus.session.signal_unsubscribe(this.signal);
        this.button?.disconnectObject(this);
        this._restore();
        this.button = null;
        this._sync();
    }
}
