/* WinCtrl color themes: stored per browser, applied before first paint. */
(function () {
    var allowed = ["light", "dark", "nord", "amber"];

    function get() {
        try {
            var t = localStorage.getItem("winctrl-theme");
            return allowed.indexOf(t) >= 0 ? t : "light";
        } catch (e) {
            return "light";
        }
    }

    function apply(name) {
        if (name === "light") delete document.documentElement.dataset.theme;
        else document.documentElement.dataset.theme = name;
    }

    apply(get());

    window.winctrlTheme = {
        get: get,
        apply: function (name) {
            if (allowed.indexOf(name) < 0) name = "light";
            try { localStorage.setItem("winctrl-theme", name); } catch (e) { /* private mode */ }
            apply(name);
        }
    };
})();
