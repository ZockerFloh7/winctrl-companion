const fields = ["host", "port", "token", "log_level", "action_timeout_minutes", "allow_dangerous_actions"];

async function loadSettings() {
    try {
        const d = await api("/api/settings");
        for (const k of fields) {
            const e = document.getElementById(k);
            if (e.type === "checkbox") e.checked = d.settings[k];
            else e.value = d.settings[k];
        }
        document.getElementById("serverStatus").textContent = d.running
            ? `Aktiv: ${d.active.host}:${d.active.port}`
            : "Kommandoserver gestoppt";

        const autostartCheck = document.getElementById("autostart");
        autostartCheck.checked = !!d.autostart;
    } catch (e) {
        notify(e.message, {kind: "error"});
    }
}

document.getElementById("autostart").onchange = async () => {
    const desired = document.getElementById("autostart").checked;
    try {
        const res = await api("/api/autostart", jsonRequest("POST", {enabled: desired}));
        document.getElementById("autostart").checked = !!res.enabled;
        notify(res.enabled ? "Autostart-Verknüpfung eingerichtet." : "Autostart entfernt.", {kind: "success"});
    } catch (e) {
        document.getElementById("autostart").checked = !desired;
        notify(`Autostart-Fehler: ${e.message}`, {kind: "error"});
    }
};

function toggleToken(btn) {
    const input = document.getElementById("token");
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.textContent = show ? "Verbergen" : "Anzeigen";
}

function generateToken() {
    document.getElementById("token").value = Array.from(
        crypto.getRandomValues(new Uint8Array(32)),
        x => x.toString(16).padStart(2, "0")
    ).join("");
    notify("Token vorbereitet — Übernehmen zum Aktivieren.");
}

const themeSelect = document.getElementById("theme");
if (themeSelect && window.winctrlTheme) {
    themeSelect.value = window.winctrlTheme.get();
    themeSelect.onchange = () => {
        window.winctrlTheme.apply(themeSelect.value);
        notify("Darstellung geändert.", {kind: "success"});
    };
}

async function applySettings(b) {
    b.disabled = true;
    const n = notify("Einstellungen werden übernommen …", {duration: 0});
    try {
        const d = {};
        for (const k of fields) {
            const e = document.getElementById(k);
            d[k] = e.type === "checkbox" ? e.checked : e.type === "number" ? Number(e.value) : e.value;
        }
        await api("/api/settings", jsonRequest("POST", d));
        await loadSettings();
        n.update("Einstellungen gespeichert und Server aktualisiert.", "success");
    } catch (e) {
        n.update(e.message, "error");
    } finally {
        b.disabled = false;
        n.dismissAfter();
    }
}

async function restoreBackup(file) {
    if (!file) return;
    if (!confirm("Alle Aktionen und Einstellungen durch das Backup ersetzen?")) return;
    const n = notify("Backup wird wiederhergestellt …", {duration: 0});
    try {
        const data = JSON.parse(await file.text());
        const res = await api("/api/backup/restore", jsonRequest("POST", data));
        await loadSettings();
        n.update(`Backup wiederhergestellt: ${res.actions} Aktionen.`, "success");
    } catch (e) {
        n.update(`Wiederherstellen fehlgeschlagen: ${e.message}`, "error");
    } finally {
        n.dismissAfter(8000);
    }
}

const backupFile = document.getElementById("backupFile");
if (backupFile) backupFile.onchange = async e => {
    const file = e.target.files[0];
    e.target.value = "";
    await restoreBackup(file);
};

async function checkUpdate(force = false) {
    const status = document.getElementById("updateStatus");
    if (!status) return;
    const btn = document.getElementById("updateCheckBtn");
    if (btn) btn.disabled = true;
    status.textContent = "Update-Prüfung läuft …";
    try {
        const d = await api("/api/update-check" + (force ? "?force=1" : ""));
        status.replaceChildren();
        if (!d.ok) {
            status.textContent = `Version ${d.current}. ${d.error}`;
            return;
        }
        if (!d.update_available) {
            status.textContent = `Version ${d.current} ist aktuell.`;
            return;
        }
        status.append(`Neue Version ${d.latest} verfügbar (installiert: ${d.current}). `);
        if (d.url) {
            const link = document.createElement("a");
            link.href = d.url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.textContent = "Release öffnen";
            status.append(link);
        }
    } catch (e) {
        status.textContent = "Update-Prüfung fehlgeschlagen: " + e.message;
    } finally {
        if (btn) btn.disabled = false;
    }
}

loadSettings();
loadLogs();
setInterval(loadLogs, 2000);
if (document.getElementById("updateStatus")) checkUpdate();
