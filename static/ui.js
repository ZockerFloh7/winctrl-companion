window.notify = function(message, {kind="info", duration, actionLabel, onAction}={}) {
    let box = document.getElementById("notifications");
    if (!box) {
        box = document.createElement("div");
        box.id = "notifications";
        Object.assign(box.style, {
            position: "fixed",
            bottom: "20px",
            right: "20px",
            zIndex: 99999,
            display: "flex",
            flexDirection: "column",
            gap: "10px",
            maxWidth: "min(560px, calc(100vw - 40px))"
        });
        document.body.append(box);
    }
    const colors = {info: "#1e40af", success: "#166534", error: "#b91c1c", warning: "#92400e"};
    const item = document.createElement("div"), text = document.createElement("span");
    item.setAttribute("role", "status");
    Object.assign(item.style, {
        padding: "13px 17px",
        borderRadius: "10px",
        background: colors[kind],
        color: "white",
        display: "flex",
        gap: "12px",
        alignItems: "center",
        boxShadow: "0 6px 22px #0003",
        whiteSpace: "pre-wrap"
    });
    text.textContent = message;
    item.append(text);
    box.append(item);
    let timer;
    const h = {
        close() { clearTimeout(timer); item.remove(); },
        update(m, k="info") { text.textContent = m; item.style.background = colors[k]; },
        dismissAfter(ms=5000) { clearTimeout(timer); timer = setTimeout(() => h.close(), ms); }
    };
    if (actionLabel) {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = actionLabel;
        b.onclick = onAction;
        item.append(b);
    }
    const close = document.createElement("button");
    close.type = "button";
    close.setAttribute("aria-label", "Hinweis schließen");
    close.textContent = "×";
    Object.assign(close.style, {
        background: "transparent",
        color: "white",
        border: "1px solid rgba(255,255,255,.6)",
        borderRadius: "6px",
        padding: "2px 8px",
        fontSize: "16px",
        lineHeight: "1.2",
        cursor: "pointer"
    });
    close.onclick = () => h.close();
    item.append(close);
    // Error messages stay longer, so they can be read. All hints can be closed.
    const ttl = duration === undefined ? (kind === "error" ? 12000 : 5000) : duration;
    if (ttl > 0) h.dismissAfter(ttl);
    return h;
};

window.api = async function(url, options={}) {
    options.headers = {...(options.headers || {}), "X-WinCtrl-Key": window.adminKey};
    const r = await fetch(url, options), d = await r.json().catch(() => ({}));
    if (!r.ok || d.ok === false) throw Error(d.error || `HTTP ${r.status}`);
    return d;
};

window.jsonRequest = (method, data) => ({
    method,
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data)
});

window.loadLogs = async () => {
    try {
        const e = document.getElementById("logs");
        if (!e) return;
        const text = (await api("/api/logs")).join("\n");
        // Rewrite only on change, so an open text selection stays.
        if (e.textContent !== text) e.textContent = text;
    } catch (e) {
        console.error(e);
    }
};

window.filterDigitsOnly = function(inputEl) {
    if (!inputEl) return;
    inputEl.addEventListener("input", () => {
        inputEl.value = inputEl.value.replace(/[^0-9]/g, "");
    });
};
