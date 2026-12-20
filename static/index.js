const pending = new Map();

function button(text, fn, cls="") {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = text;
    b.onclick = fn;
    b.className = cls;
    return b;
}

function statusRow(row, badge, active) {
    row.classList.toggle("inactive", !active);
    badge.textContent = active ? "Aktiv" : "Deaktiviert";
}

async function loadActions() {
    try {
        const all = await api("/api/actions"), body = document.getElementById("actions");
        body.replaceChildren();
        for (const a of all) {
            const row = document.createElement("tr");
            const check = document.createElement("input");
            check.type = "checkbox";
            check.checked = a.enabled;
            check.title = "Aktion aktivieren/deaktivieren";
            check.setAttribute("aria-label", `Aktion ${a.name} aktivieren`);

            const name = document.createElement("input");
            name.value = a.name;
            name.setAttribute("aria-label", "Name der Aktion");

            const trigger = document.createElement("input");
            trigger.value = a.trigger;
            trigger.placeholder = "/netflix";
            trigger.setAttribute("aria-label", "Trigger");

            const timeout = document.createElement("input");
            timeout.type = "text";
            timeout.inputMode = "numeric";
            timeout.placeholder = "Standard";
            timeout.value = (a.timeout_minutes !== null && a.timeout_minutes !== undefined) ? a.timeout_minutes : "";
            timeout.title = "Zeitlimit in ganzen Minuten (leer = Standard)";
            timeout.setAttribute("aria-label", "Zeitlimit in Minuten");
            filterDigitsOnly(timeout);

            const category = createCategorySelect(a.category || "");
            const meta = document.createElement("div"); meta.className = "action-meta";
            const dirtyHint = document.createElement("span");
            dirtyHint.className = "dirty-hint";
            dirtyHint.textContent = "Ungespeichert";
            dirtyHint.hidden = true;
            meta.append(category, dirtyHint);
            const badge = document.createElement("span");
            badge.className = "badge";
            statusRow(row, badge, a.enabled);

            for (const el of [check, name, trigger, timeout, badge, meta]) {
                const td = document.createElement("td");
                td.append(el);
                row.append(td);
            }

            check.onchange = async () => {
                const desired = check.checked;
                check.disabled = true;
                try {
                    await api(`/api/actions/${a.id}`, jsonRequest("PUT", {enabled: desired}));
                    a.enabled = desired;
                    statusRow(row, badge, desired);
                    notify(desired ? "Aktion aktiviert." : "Aktion deaktiviert.", {kind: "success"});
                } catch (e) {
                    check.checked = a.enabled;
                    notify(e.message, {kind: "error"});
                } finally {
                    check.disabled = false;
                }
            };

            const controls = document.createElement("td");
            const controlsBox = document.createElement("div");
            controlsBox.className = "action-buttons";
            controls.append(controlsBox);

            const readRow = () => ({
                name: name.value, trigger: trigger.value,
                timeout: timeout.value, category: category.value
            });
            let snapshot = readRow();
            const checkDirty = () => {
                const cur = readRow();
                const dirty = Object.keys(cur).some(k => cur[k] !== snapshot[k]);
                row.classList.toggle("dirty", dirty);
                dirtyHint.hidden = !dirty;
            };

            const save = button("Speichern", async () => {
                save.disabled = true;
                const n = notify("Speichern läuft …", {duration: 0});
                try {
                    let trigVal = trigger.value.trim();
                    if (!trigVal) throw Error("Trigger darf nicht leer sein (z.B. /netflix).");
                    if (!trigVal.startsWith("/")) trigVal = "/" + trigVal;
                    const rawTo = timeout.value.trim();
                    const timeoutVal = rawTo === "" ? null : parseInt(rawTo, 10);
                    await api(`/api/actions/${a.id}`, jsonRequest("PUT", {
                        name: name.value.trim(),
                        trigger: trigVal,
                        timeout_minutes: timeoutVal,
                        category: category.value
                    }));
                    trigger.value = trigVal;
                    snapshot = readRow();
                    checkDirty();
                    n.update("Gespeichert.", "success");
                } catch (e) {
                    n.update(e.message, "error");
                } finally {
                    save.disabled = false;
                    n.dismissAfter();
                }
            });
            save.title = "Änderungen speichern (Enter)";
            controlsBox.append(save);

            controlsBox.append(button("Bearbeiten", () => {
                if (row.classList.contains("dirty") && !confirm("Ungespeicherte Änderungen verwerfen?")) return;
                location.href = `/editor/${a.id}`;
            }, "primary"));

            const testBtn = button("Testlauf", async () => {
                testBtn.disabled = true;
                const n = notify("Testlauf angefordert …", {duration: 0});
                try {
                    const rawTo = timeout.value.trim();
                    const timeoutVal = rawTo === "" ? null : parseInt(rawTo, 10);
                    const job = await api(`/api/actions/${a.id}/test`, jsonRequest("POST", {timeout_minutes: timeoutVal}));
                    while (true) {
                        const s = await api(`/api/tests/${job.id}`);
                        if (s.state === "running") n.update("Testlauf läuft …");
                        if (s.state === "done") { n.update("Testlauf abgeschlossen.", "success"); break; }
                        if (s.state === "stopped") { n.update("Testlauf abgebrochen.", "warning"); break; }
                        if (s.state === "error") throw Error(s.error);
                        await new Promise(r => setTimeout(r, 400));
                    }
                } catch (e) {
                    n.update(`Fehler: ${e.message}`, "error");
                } finally {
                    testBtn.disabled = false;
                    n.dismissAfter(6000);
                }
            });
            testBtn.title = "Testlauf nutzt das aktuelle Zeitlimit aus der Zeile, auch ungespeichert.";
            controlsBox.append(testBtn);

            controlsBox.append(button("Export", () => location.href = `/api/actions/${a.id}/export`));
            controlsBox.append(button("Löschen", () => deleteAction(a.id, row), "danger"));

            row.append(controls);
            for (const el of [name, trigger, timeout]) el.addEventListener("input", checkDirty);
            category.addEventListener("change", checkDirty);
            for (const el of [name, trigger, timeout]) el.addEventListener("keydown", e => {
                if (e.key === "Enter") { e.preventDefault(); save.click(); }
            });
            body.append(row);
        }
    } catch (e) {
        notify(e.message, {kind: "error"});
    }
}

let actionDefaultTimeout = 1;

async function loadDefaults() {
    try {
        const d = await api("/api/settings");
        const minutes = d && d.settings && Number(d.settings.action_timeout_minutes);
        if (minutes > 0) actionDefaultTimeout = minutes;
    } catch (e) { /* keep default 1 */ }
}

function openNewAction() {
    const dialog = document.getElementById("newActionDialog");
    if (!dialog) return;
    const slot = document.getElementById("newCategorySlot");
    if (slot && !slot.firstChild && window.createCategorySelect) {
        const category = window.createCategorySelect("");
        category.id = "newCategory";
        slot.append(category);
    }
    document.getElementById("newName").value = "";
    document.getElementById("newTrigger").value = "";
    const category = document.getElementById("newCategory");
    if (category) {
        category.value = "";
        category.dispatchEvent(new Event("change"));
    }
    document.getElementById("newTimeout").value = String(actionDefaultTimeout);
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    document.getElementById("newName").focus();
}

function closeNewAction() {
    const dialog = document.getElementById("newActionDialog");
    if (!dialog) return;
    if (typeof dialog.close === "function") dialog.close();
    else dialog.removeAttribute("open");
}

async function createAction(e, btn, editAfter = false) {
    if (e) e.preventDefault();
    if (btn) btn.disabled = true;

    try {
        const nameInput = document.getElementById("newName");
        const trigInput = document.getElementById("newTrigger");
        const timeoutInput = document.getElementById("newTimeout");

        const nameVal = nameInput.value.trim();
        let trigVal = trigInput.value.trim();
        const rawTo = timeoutInput.value.trim();
        const timeoutVal = rawTo === "" ? null : parseInt(rawTo, 10);

        if (!nameVal) throw Error("Aktionsname darf nicht leer sein.");
        if (!trigVal) throw Error("Aufrufparameter darf nicht leer sein (z.B. /netflix).");
        if (!trigVal.startsWith("/")) trigVal = "/" + trigVal;

        const created = await api("/api/actions", jsonRequest("POST", {
            name: nameVal,
            trigger: trigVal,
            category: document.getElementById("newCategory").value.trim(),
            timeout_minutes: timeoutVal
        }));

        closeNewAction();
        if (editAfter) {
            if (created && created.id) location.href = `/editor/${created.id}`;
            return;
        }

        await loadActions();
        notify("Aktion erfolgreich angelegt (deaktiviert).", {kind: "success"});
    } catch (err) {
        notify(err.message, {kind: "error"});
    } finally {
        if (btn) btn.disabled = false;
    }
}

function deleteAction(id, row) {
    if (pending.has(id)) return;
    row.hidden = true;
    let done = false;
    const end = Date.now() + 5000;
    const n = notify("Löschen vorgemerkt — noch 5 Sekunden", {
        kind: "warning",
        duration: 0,
        actionLabel: "Rückgängig",
        onAction: () => {
            if (done) return;
            done = true;
            clearTimeout(timer);
            clearInterval(tick);
            pending.delete(id);
            row.hidden = false;
            n.close();
            notify("Löschen rückgängig gemacht.", {kind: "success"});
        }
    });
    const tick = setInterval(() => n.update(`Löschen vorgemerkt — noch ${Math.max(0, Math.ceil((end - Date.now()) / 1000))} Sekunden`, "warning"), 100);
    const timer = setTimeout(async () => {
        done = true;
        clearInterval(tick);
        pending.delete(id);
        n.close();
        try {
            await api(`/api/actions/${id}`, {method: "DELETE"});
            row.remove();
            notify("Aktion gelöscht.", {kind: "success"});
        } catch (e) {
            row.hidden = false;
            notify(e.message, {kind: "error"});
        }
    }, 5000);
    pending.set(id, true);
}

document.getElementById("importFile").onchange = async e => {
    try {
        if (!e.target.files[0]) return;
        await api("/api/actions/import", jsonRequest("POST", JSON.parse(await e.target.files[0].text())));
        await loadActions();
        notify("Aktion importiert — deaktiviert.", {kind: "success"});
    } catch (e) {
        notify(e.message, {kind: "error"});
    } finally {
        e.target.value = "";
    }
};

filterDigitsOnly(document.getElementById("newTimeout"));
const newActionDialog = document.getElementById("newActionDialog");
if (newActionDialog) newActionDialog.addEventListener("click", e => {
    if (e.target === newActionDialog) closeNewAction();
});
window.addEventListener("beforeunload", e => {
    if (document.querySelector("tr.dirty")) { e.preventDefault(); e.returnValue = ""; }
});
window.addEventListener("DOMContentLoaded", () => { loadDefaults(); loadActions(); });
loadLogs();
setInterval(loadLogs, 2000);
