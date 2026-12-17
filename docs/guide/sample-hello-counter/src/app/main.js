/*
 * Hello Counter: the smallest useful Brookesia JS app.
 * The button in res/screens/main.json fires the action "hello.tap"; the app counts taps and writes the
 * result through a binding ("count" on /main/card/count), then plays a short pop animation.
 */
var count = 0;
var COUNT_PATH = "/main/card/count";

function gui(fn, params) {
    var r = JSON.parse(brookesia.call_service_function("SystemGui", fn, JSON.stringify(params), 3000));
    if (!r.success) brookesia.print("[hello] " + fn + " failed: " + r.error);
    return r;
}

function show() {
    gui("SetBindings", { Updates: [
        { Path: COUNT_PATH, Key: "text", Value: String(count) },
        { Path: "/main/card/hint", Key: "text", Value: count === 1 ? "1 tap" : count + " taps" }
    ] });
}

globalThis.brookesia_app = {
    on_start: function () {
        gui("SubscribeAction", { Action: "hello.tap" });
        gui("SubscribeAction", { Action: "hello.reset" });
        show();
        return true;
    },
    on_action: function (action) {
        if (action === "hello.tap") count += 1;
        if (action === "hello.reset") count = 0;
        show();
        return true;
    },
    on_stop: function () { return true; }
};

brookesia.print("[hello] loaded");
