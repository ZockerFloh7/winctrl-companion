let workspace, saved, lastSeq = 0;
let currentJobId = null;
let pollTimer = null;
let savedTimeout = "";
let loading = false;

const definitions = [];
function action(type, label, value="", color=160, options=null) {
    definitions.push({
        type: "winctrl_" + type,
        message0: label + (value !== null ? " %1" : ""),
        args0: value === null ? [] : [
            options
                ? {type: "field_dropdown", name: "VALUE", options}
                : {type: "field_input", name: "VALUE", text: String(value)}
        ],
        previousStatement: null,
        nextStatement: null,
        colour: color
    });
}

definitions.push({type: "winctrl_when", message0: "Wenn Aktion gestartet wird", nextStatement: null, colour: 230});
action("start_app", "Programm starten", "notepad.exe");
action("start_app_hidden", "Programm unsichtbar starten (ohne Fenster)", "powershell -NoProfile -File C:\\Skripte\\skript.ps1");
action("open_url", "Webseite öffnen", "https://example.com");
action("focus_window", "Fenster fokussieren", "Editor");
action("press_key", "Taste drücken", "enter", 20);
action("hotkey", "Tastenkombination", "ctrl+s", 20);
action("type_text", "Text tippen (ASCII)", "Hallo", 20);
action("paste_text", "Text einfügen (Unicode)", "Hallo Welt", 20);
definitions.push({
    type: "winctrl_paste_text_value",
    message0: "Text einfügen %1",
    args0: [{type: "input_value", name: "TEXT"}],
    previousStatement: null,
    nextStatement: null,
    colour: 20,
    tooltip: "Fügt den Text aus einem verbundenen Wertblock ein (Unicode), z. B. Parameter, Variable, Text oder Zwischenablage."
});
action("set_clipboard", "Text in Zwischenablage kopieren", "Hallo Welt", 20);
action("mouse_move", "Maus bewegen zu X,Y", "500,400", 260);
action("mouse_drag", "Mit linker Taste ziehen zu X,Y", "700,400", 260);
action("mouse_click", "Mausklick", "left", 260, [["Links", "left"], ["Rechts", "right"], ["Doppelklick", "double"], ["Mitte", "middle"]]);
action("scroll", "Scrollen (negativ = abwärts)", "3", 260);
action("media", "Medienaktion", "play_pause", 120, [["Play/Pause", "play_pause"], ["Nächster Titel", "next"], ["Vorheriger Titel", "prev"], ["Stopp", "stop"], ["Lauter", "volume_up"], ["Leiser", "volume_down"], ["Stumm", "mute"]]);
action("wait", "Warte Sekunden", "1", 290);
action("lock_pc", "PC sperren", null, 0);
definitions.push({
    type: "winctrl_shutdown_pc",
    message0: "PC %1 %2 jetzt",
    args0: [
        {type: "field_dropdown", name: "ACTION", options: [["Herunterfahren", "shutdown"], ["Neustarten", "restart"], ["Abmelden", "logoff"], ["Ruhezustand", "hibernate"]]},
        {type: "field_checkbox", name: "NOW", text: "", checked: false}
    ],
    message1: "in %1 %2",
    args1: [
        {type: "field_input", name: "DELAY", text: "10"},
        {type: "field_dropdown", name: "UNIT", options: [["Sekunden", "seconds"], ["Minuten", "minutes"], ["Stunden", "hours"]]}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 0,
    tooltip: "PC-Aktion: Herunterfahren, Neustarten, Abmelden oder Ruhezustand. Häkchen setzen für sofort, sonst Wartezeit in Sekunden, Minuten oder Stunden. Abmelden und Ruhezustand gehen nur sofort."
});

definitions.push({
    type: "winctrl_log",
    message0: "Logge %1 %2",
    args0: [
        {type: "field_dropdown", name: "LEVEL", options: [["Info", "INFO"], ["Warnung", "WARNING"], ["Fehler", "ERROR"], ["Debug", "DEBUG"]]},
        {type: "input_value", name: "TEXT"}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 45,
    tooltip: "Schreibt einen Text ins Log. Der Text kann aus einem Wertblock kommen, z. B. Variable, Parameter oder Text."
});

definitions.push({
    type: "winctrl_return",
    message0: "Rückgabewert senden %1",
    args0: [{type: "field_input", name: "VALUE", text: "OK"}],
    previousStatement: null,
    nextStatement: null,
    colour: 180,
    tooltip: "Sendet einen Text als Rückgabewert an den Client (z.B. ioBroker)"
});
definitions.push({
    type: "winctrl_return_value",
    message0: "Rückgabewert senden %1",
    args0: [{type: "input_value", name: "TEXT"}],
    previousStatement: null,
    nextStatement: null,
    colour: 180,
    tooltip: "Sendet einen Variablenwert oder Ausdruck als Rückgabewert an den Client"
});

for (const [type, label, value] of [["window_exists", "Fenster vorhanden", "Editor"], ["file_exists", "Datei vorhanden", "C:\\Windows\\notepad.exe"]]) {
    definitions.push({
        type: "winctrl_" + type,
        message0: label + " %1",
        args0: [{type: "field_input", name: "VALUE", text: value}],
        output: "Boolean",
        colour: 210
    });
}
definitions.push({type: "winctrl_clipboard", message0: "Zwischenablage lesen", output: "String", colour: 210});

definitions.push({
    type: "winctrl_screenshot",
    message0: "Screenshot speichern unter %1 Bildschirm %2 Bereich %3",
    args0: [
        {type: "field_input", name: "VALUE", text: "%USERPROFILE%\\Pictures\\WinCtrl\\screenshot.png"},
        {type: "field_dropdown", name: "SCREEN", options: [["Alle Monitore", "all"], ["Hauptmonitor", "primary"], ["Zweiter Monitor", "secondary"]]},
        {type: "field_input", name: "AREA", text: ""}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 200,
    tooltip: "Speichert ein Bildschirmfoto ohne externes Programm. Format nach Endung: .png, .jpg oder .bmp. " +
        "Bereich leer = ganzer Bildschirm. Sonst links,oben,rechts,unten – am besten mit dem Assistenten aufziehen. " +
        "Die Bildschirm-Auswahl gilt nur, wenn der Bereich leer ist. " +
        "„Zweiter Monitor“ ist der Monitor neben dem Hauptmonitor, bei mehreren der linke. " +
        "%VARIABLEN% werden ersetzt, {zeit} wird zu einem Zeitstempel (z. B. screenshot_{zeit}.png). " +
        "Eine vorhandene Datei wird überschrieben."
});
definitions.push({
    type: "winctrl_screenshot_path",
    message0: "Pfad des letzten Screenshots",
    output: "String",
    colour: 200,
    tooltip: "Vollständiger Pfad der zuletzt in dieser Aktion gespeicherten Datei, z. B. für „Rückgabewert senden“"
});

const cat = (name, types) => ({kind: "category", name, contents: types.map(type => ({kind: "block", type}))});
const toolbox = {
    kind: "categoryToolbox",
    contents: [
        cat("WinCtrl", ["winctrl_when", "winctrl_return_value", "winctrl_log", "winctrl_param"]),
        cat("Logik", ["controls_if", "logic_compare", "logic_operation", "logic_negate", "logic_boolean"]),
        cat("Schleifen", ["controls_repeat_ext", "controls_whileUntil", "winctrl_loop", "controls_flow_statements", "winctrl_try_catch", "winctrl_retry", "winctrl_error_message"]),
        {kind: "category", name: "Variablen", custom: "VARIABLE"},
        cat("Werte", ["math_number", "math_arithmetic", "text"]),
        cat("Fenster", ["winctrl_focus_window_value", "winctrl_close_window_value", "winctrl_minimize_window_value", "winctrl_maximize_window_value", "winctrl_wait_window_value", "winctrl_move_window_value", "winctrl_resize_window_value", "winctrl_window_bounds_value", "winctrl_window_exists_value"]),
        cat("Programme", ["winctrl_start_app_value", "winctrl_start_app_hidden_value", "winctrl_open_url_value", "winctrl_process_running_value", "winctrl_if_process_value"]),
        cat("Eingabe & Maus", ["winctrl_type_text_value", "winctrl_paste_text_value", "winctrl_set_clipboard_value", "winctrl_press_key_choice", "winctrl_press_key_value", "winctrl_hotkey_two", "winctrl_hotkey_three", "winctrl_hotkey_value", "winctrl_mouse_click", "winctrl_double_click", "winctrl_mouse_move_value", "winctrl_mouse_drag_value", "winctrl_mouse_click_at_value", "winctrl_scroll_value"]),
        cat("Bilderkennung", ["winctrl_image_exists_value", "winctrl_image_position_value", "winctrl_wait_image_value", "winctrl_click_image_value"]),
        cat("OCR", ["winctrl_read_text_value", "winctrl_wait_text_value", "winctrl_click_text_value"]),
        cat("Medien", ["winctrl_media", "winctrl_mute", "winctrl_media_next", "winctrl_media_previous", "winctrl_volume_value"]),
        cat("System", ["winctrl_screenshot_value", "winctrl_screenshot_path", "winctrl_monitor_off", "winctrl_wait_value", "winctrl_clipboard", "winctrl_file_exists_value", "winctrl_notify_value", "winctrl_lock_pc", "winctrl_shutdown_pc"])
    ]
};

definitions.push({
    type: "winctrl_param",
    message0: "Parameter %1 Standard-Wert %2",
    args0: [
        {type: "field_input", name: "NAME", text: "title"},
        {type: "field_input", name: "DEFAULT", text: ""}
    ],
    output: "String",
    colour: 30,
    tooltip: "Liest einen Parameter aus dem Aufruf, z. B. /netflix?title=Haus. Fehlt der Parameter, gilt der Standardwert."
});

function state() { return Blockly.serialization.workspaces.save(workspace); }
function loadState(d) { Blockly.serialization.workspaces.load(d, workspace); }

function appendLog(level, message, time="") {
    const line = document.createElement("div");
    line.className = "log" + level;
    line.textContent = `${time} ${level} ${message}`;
    const box = document.getElementById("runLog");
    box.append(line);
    if (document.getElementById("autoScroll").checked) box.scrollTop = box.scrollHeight;
}
function clearRunLog() { document.getElementById("runLog").replaceChildren(); }
function toggleLog() { const b = document.getElementById("runLog"); b.hidden = !b.hidden; }

function paintStatus(kind) {
    const status = document.getElementById("testStatus");
    if (!status) return;
    status.classList.remove("is-running", "is-success", "is-error", "is-stopped");
    if (kind) status.classList.add("is-" + kind);
}

function setButtonRunning(running) {
    const btn = document.getElementById("toggleRunBtn");
    const status = document.getElementById("testStatus");
    if (!btn) return;
    if (running) {
        btn.className = "btn-stop";
        btn.innerHTML = `<span class="icon-stop"></span><span class="btn-text">Stopp</span>`;
        btn.title = "Laufenden Testlauf sofort beenden (Force Stop)";
        if (status) status.textContent = "Läuft …";
        paintStatus("running");
    } else {
        btn.className = "btn-play";
        btn.innerHTML = `<span class="icon-play"></span><span class="btn-text">Testlauf</span>`;
        btn.title = "Testlauf starten";
        if (status) status.classList.remove("is-running");
        updateDirty();
    }
}

function showStatus(s) {
    const names = {
        requesting: "Angefordert …",
        starting: "Startet …",
        running: "Läuft …",
        done: "Erfolgreich",
        stopped: "Abgebrochen",
        error: "Fehlgeschlagen",
        client_error: "Fehlgeschlagen"
    };
    document.getElementById("testStatus").textContent = names[s.state] || s.state;
    const kind = ["running", "starting", "requesting"].includes(s.state) ? "running"
        : s.state === "done" ? "success"
        : s.state === "stopped" ? "stopped"
        : ["error", "client_error"].includes(s.state) ? "error" : null;
    paintStatus(kind);
    if (s.id) document.getElementById("runId").textContent = "Lauf " + s.id.slice(0, 8);

    for (const line of s.logs || []) {
        if (line.seq > lastSeq) {
            appendLog(line.level, line.message, line.time);
            lastSeq = line.seq;
        }
    }
    if (s.state === "client_error") appendLog("ERROR", s.error);

    if (["done", "stopped", "error", "client_error"].includes(s.state)) {
        if (s.return_value) {
            appendLog("INFO", "Rückgabewert: " + s.return_value);
        }
        setButtonRunning(false);
        currentJobId = null;
    }
}

async function handlePlayStop(btn) {
    if (currentJobId) {
        btn.disabled = true;
        appendLog("WARNING", "Force-Stop angefordert …");
        try {
            await api(`/api/tests/${currentJobId}/stop`, jsonRequest("POST", {}));
            notify("Stop-Befehl gesendet.", {kind: "warning"});
        } catch (e) {
            notify(`Stop-Fehler: ${e.message}`, {kind: "error"});
        } finally {
            btn.disabled = false;
        }
        return;
    }

    if (!workspace) return notify("Blockly nicht bereit.", {kind: "error"});
    clearRunLog();
    lastSeq = 0;
    appendLog("INFO", "Testlauf angefordert …");

    const rawTo = document.getElementById("scriptTimeout").value.trim();
    const timeoutMin = rawTo === "" ? null : parseInt(rawTo, 10);
    const params = {};
    const paramsInput = document.getElementById("testParams");
    if (paramsInput) {
        const query = paramsInput.value.trim().replace(/^[?&]+/, "");
        for (const [k, v] of new URLSearchParams(query)) { if (k) params[k] = v; }
    }
    btn.disabled = true;

    try {
        const blocklyData = state();
        const job = await api(`/api/actions/${actionData.id}/test`, jsonRequest("POST", {
            blockly: blocklyData,
            timeout_minutes: timeoutMin,
            params
        }));
        currentJobId = job.id;
        setButtonRunning(true);
        notify("Testlauf gestartet.", {kind: "info"});

        if (pollTimer) clearInterval(pollTimer);
        pollTimer = setInterval(async () => {
            if (!currentJobId) {
                clearInterval(pollTimer);
                return;
            }
            try {
                const s = await api(`/api/tests/${currentJobId}`);
                showStatus(s);
                if (["done", "stopped", "error"].includes(s.state)) {
                    clearInterval(pollTimer);
                    pollTimer = null;
                }
            } catch (err) {
                showStatus({state: "client_error", error: err.message, logs: []});
                clearInterval(pollTimer);
                pollTimer = null;
            }
        }, 300);

    } catch (e) {
        notify(`Start fehlgeschlagen: ${e.message}`, {kind: "error"});
        appendLog("ERROR", e.message);
        setButtonRunning(false);
        document.getElementById("testStatus").textContent = "Fehlgeschlagen";
        paintStatus("error");
    } finally {
        btn.disabled = false;
    }
}

async function saveBlockly(b) {
    if (!workspace) return;
    b.disabled = true;
    const n = notify("Speichern läuft …", {duration: 0});
    try {
        const blockly = state();
        const rawTo = document.getElementById("scriptTimeout").value.trim();
        const timeoutMin = rawTo === "" ? null : parseInt(rawTo, 10);
        await api(`/api/actions/${actionData.id}`, jsonRequest("PUT", {
            blockly,
            timeout_minutes: timeoutMin
        }));
        saved = state();
        savedTimeout = rawTo;
        actionData.timeout_minutes = timeoutMin;
        updateDirty();
        n.update("Blockly-Plan gespeichert.", "success");
    } catch (e) {
        n.update(e.message, "error");
    } finally {
        b.disabled = false;
        n.dismissAfter();
    }
}

function editorTimeoutValue() {
    const el = document.getElementById("scriptTimeout");
    return el ? el.value.trim() : "";
}

function isDirty() {
    if (!workspace) return false;
    if (editorTimeoutValue() !== savedTimeout) return true;
    try {
        return JSON.stringify(state()) !== JSON.stringify(saved);
    } catch (e) {
        return false;
    }
}

function updateDirty() {
    const dirty = isDirty();
    const hint = document.getElementById("dirtyHint");
    if (hint) hint.hidden = !dirty;
    const discard = document.getElementById("discardBtn");
    if (discard) discard.hidden = !dirty;
    const btn = document.getElementById("toggleRunBtn");
    if (btn && currentJobId === null) {
        btn.title = dirty
            ? "Testlauf nutzt den aktuellen, ungespeicherten Stand"
            : "Testlauf starten";
    }
}

function canHistory(redo) {
    if (!workspace) return false;
    try {
        const stack = redo
            ? (workspace.getRedoStack ? workspace.getRedoStack() : workspace.redoStack_)
            : (workspace.getUndoStack ? workspace.getUndoStack() : workspace.undoStack_);
        return !!(stack && stack.length);
    } catch (e) {
        return false;
    }
}

function updateHistoryButtons() {
    const undo = document.getElementById("undoBtn"), redo = document.getElementById("redoBtn");
    if (undo) undo.disabled = !canHistory(false);
    if (redo) redo.disabled = !canHistory(true);
}

function historyAction(redo) {
    if (!workspace) return notify("Blockly ist noch nicht geladen.", {kind: "warning"});
    if (!canHistory(redo)) return;
    workspace.undo(redo);
}

function discardChanges() {
    if (!workspace) return;
    if (isDirty() && !confirm("Ungespeicherte Änderungen verwerfen?")) return;
    loading = true;
    try {
        loadState(saved);
    } finally {
        loading = false;
    }
    const toEl = document.getElementById("scriptTimeout");
    if (toEl) toEl.value = savedTimeout;
    updateDirty();
    updateHistoryButtons();
    notify("Letzter Speicherstand wiederhergestellt.", {kind: "success"});
}

function exportBlockly() {
    if (!workspace) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(state(), null, 2)], {type: "application/json"}));
    const a = document.createElement("a");
    a.href = url;
    a.download = "aktion.blockly.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    notify("Blockly-Export erstellt.", {kind: "success"});
}

function blocklyTheme() {
    if (document.documentElement.dataset.theme !== "dark") return null;
    try {
        return Blockly.Theme.defineTheme("winctrl_dark", {
            base: Blockly.Themes.Classic,
            componentStyles: {
                workspaceBackgroundColour: "#0f172a",
                toolboxBackgroundColour: "#1e293b",
                toolboxForegroundColour: "#e2e8f0",
                flyoutBackgroundColour: "#1e293b",
                flyoutForegroundColour: "#e2e8f0",
                flyoutOpacity: 1,
                scrollbarColour: "#475569",
                scrollbarOpacity: 0.7,
                insertionMarkerColour: "#ffffff",
                insertionMarkerOpacity: 0.3,
                cursorColour: "#ffffff"
            }
        });
    } catch (e) {
        return null;
    }
}

window.addEventListener("beforeunload", e => {
    if (isDirty()) { e.preventDefault(); e.returnValue = ""; }
});

function init() {
    if (!window.Blockly) {
        notify("Blockly konnte nicht geladen werden. Seite neu laden.", {kind: "error", duration: 0});
        return;
    }
    applyGroupColours();
    Blockly.defineBlocksWithJsonArray(definitions);
    addValueShadows();
    addPcShutdownToggle();
    const gridColour = getComputedStyle(document.documentElement).getPropertyValue("--grid-line").trim() || "#cbd5e1";
    const options = {
        toolbox,
        trashcan: true,
        scrollbars: true,
        zoom: {controls: true, wheel: true},
        grid: {spacing: 25, length: 3, colour: gridColour, snap: true}
    };
    const theme = blocklyTheme();
    if (theme) options.theme = theme;
    workspace = Blockly.inject("blocklyDiv", options);
    saved = actionData.blockly;
    if (!saved?.blocks?.blocks?.length) {
        saved = {blocks: {languageVersion: 0, blocks: [
            {type: "winctrl_when", x: 50, y: 50}
        ]}};
    }
    loading = true;
    try {
        loadState(saved);
    } catch (e) {
        notify(`Workspacefehler: ${e.message}`, {kind: "error", duration: 0});
    }
    loading = false;
    try {
        saved = state();
    } catch (e) { /* keep previous saved state */ }
    savedTimeout = editorTimeoutValue();
    updateHistoryButtons();
    updateDirty();
    const timeoutInput = document.getElementById("scriptTimeout");
    timeoutInput.addEventListener("input", updateDirty);
    document.getElementById("workspaceImport").onchange = async e => {
        try {
            if (!e.target.files[0]) return;
            const data = JSON.parse(await e.target.files[0].text()), backup = state();
            try {
                loadState(data.blockly || data);
            } catch (error) {
                loadState(backup);
                throw error;
            }
            notify("Blockly importiert — noch nicht gespeichert.", {kind: "success"});
        } catch (e) {
            notify(e.message, {kind: "error"});
        } finally {
            e.target.value = "";
        }
    };
    filterDigitsOnly(timeoutInput);
    window.addEventListener("resize", () => Blockly.svgResize(workspace));
    workspace.addChangeListener(e => {
        updateHistoryButtons();
        if (loading) return;
        if (e && !e.isUiEvent) updateDirty();
        if (e && ["selected", "create", "delete"].includes(e.type)) updateWizard();
    });
    initBlockSearch();
}


// WinCtrl Feature Pack: appended to definitions/toolbox BEFORE init().
action("double_click", "Doppelklick", null, 260);
action("close_window", "Fenster schließen (Titel enthält)", "Editor", 160);
action("minimize_window", "Fenster minimieren (Titel enthält)", "Editor", 160);
action("maximize_window", "Fenster maximieren (Titel enthält)", "Editor", 160);
action("volume", "Lautstärke setzen in %", "50", 120);
action("mute", "Lautstärke stumm", "on", 120, [["Ein", "on"], ["Aus", "off"]]);
action("media_next", "Medien: nächster Titel", null, 120);
action("media_previous", "Medien: vorheriger Titel", null, 120);
definitions.push({
    type: "winctrl_monitor_off",
    message0: "Bildschirm %1",
    args0: [{type: "field_dropdown", name: "VALUE", options: [["ausschalten", "off"], ["einschalten", "on"]]}],
    previousStatement: null,
    nextStatement: null,
    colour: 210,
    tooltip: "Schaltet alle Monitore zusammen in den Ruhezustand oder versucht, sie einzuschalten. " +
        "Hinweis: Das Einschalten klappt nicht bei jedem Monitor (z. B. an DisplayPort). " +
        "Maus oder Tastatur wecken den Bildschirm zuverlässig."
});
definitions.push({type:"winctrl_process_running",message0:"Prozess läuft %1",args0:[{type:"field_input",name:"VALUE",text:"notepad.exe"}],output:"Boolean",colour:210});
definitions.push({type:"winctrl_if_process",message0:"Wenn Prozess läuft %1",args0:[{type:"field_input",name:"VALUE",text:"notepad.exe"}],message1:"dann %1",args1:[{type:"input_statement",name:"DO"}],message2:"sonst %1",args2:[{type:"input_statement",name:"ELSE"}],previousStatement:null,nextStatement:null,colour:210});
definitions.push({type:"winctrl_wait_window",message0:"Warten bis Fenster existiert %1 maximal %2 Sekunden",args0:[{type:"field_input",name:"VALUE",text:"Editor"},{type:"field_number",name:"SECONDS",value:10,min:0,max:7200}],previousStatement:null,nextStatement:null,colour:290});
definitions.push({type:"winctrl_loop",message0:"Wiederhole bis Abbruch %1",args0:[{type:"input_statement",name:"DO"}],previousStatement:null,nextStatement:null,colour:120,tooltip:"Mit Schleife abbrechen beenden. Das Aktionszeitlimit bleibt aktiv."});
const OCR_TOOLTIP = "Texterkennung mit Tesseract. Bereich leer = ganzer Bildschirm, sonst links,oben,rechts,unten. Am besten mit dem Assistenten aufnehmen: Block auswählen, dann Bereich im Vollbild aufziehen.";
function ocrArgs() {
    return [
        {type: "field_input", name: "AREA", text: ""},
        {type: "field_dropdown", name: "SCREEN", options: [["Alle Monitore", "all"], ["Hauptmonitor", "primary"], ["Zweiter Monitor", "secondary"]]},
        {type: "field_dropdown", name: "LANG", options: [["Deutsch + Englisch", "deu+eng"], ["Deutsch", "deu"], ["Englisch", "eng"]]}
    ];
}
definitions.push({
    type: "winctrl_read_text",
    message0: "Text lesen Bereich %1 Bildschirm %2 Sprache %3",
    args0: ocrArgs(),
    output: "String",
    colour: 190,
    tooltip: OCR_TOOLTIP
});
definitions.push({
    type: "winctrl_wait_text",
    message0: "Warten bis Text erscheint %1 Bereich %2 Bildschirm %3 Sprache %4 maximal %5 Sekunden",
    args0: [{type: "field_input", name: "VALUE", text: "OK"}, ...ocrArgs(), {type: "field_number", name: "SECONDS", value: 10, min: 0, max: 7200}],
    previousStatement: null,
    nextStatement: null,
    colour: 190,
    tooltip: OCR_TOOLTIP
});
definitions.push({
    type: "winctrl_click_text",
    message0: "Auf Text klicken %1 Bereich %2 Bildschirm %3 Sprache %4 Maustaste %5",
    args0: [{type: "field_input", name: "VALUE", text: "OK"}, ...ocrArgs(), {type: "field_dropdown", name: "BUTTON", options: [["Links", "left"], ["Rechts", "right"], ["Doppelklick", "double"], ["Mitte", "middle"]]}],
    previousStatement: null,
    nextStatement: null,
    colour: 260,
    tooltip: OCR_TOOLTIP
});
definitions.push({
    type: "winctrl_move_window",
    message0: "Fenster verschieben %1 nach X,Y %2",
    args0: [{type: "field_input", name: "VALUE", text: "Editor"}, {type: "field_input", name: "POS", text: "100,100"}],
    previousStatement: null,
    nextStatement: null,
    colour: 160,
    tooltip: "Verschiebt das Fenster. Die linke obere Ecke liegt danach bei X,Y."
});
definitions.push({
    type: "winctrl_resize_window",
    message0: "Fenster Größe ändern %1 auf Breite,Höhe %2",
    args0: [{type: "field_input", name: "VALUE", text: "Editor"}, {type: "field_input", name: "SIZE", text: "800,600"}],
    previousStatement: null,
    nextStatement: null,
    colour: 160,
    tooltip: "Ändert Breite und Höhe des Fensters."
});
definitions.push({
    type: "winctrl_window_bounds",
    message0: "Fensterposition und -größe (X,Y,B,H) %1",
    args0: [{type: "field_input", name: "VALUE", text: "Editor"}],
    output: "String",
    colour: 160,
    tooltip: "Liefert X,Y,Breite,Höhe des Fensters als Text, z.B. für eine Variable."
});
definitions.push({
    type: "winctrl_try_catch",
    message0: "Versuche %1 bei Fehler %2",
    args0: [{type: "input_statement", name: "DO"}, {type: "input_statement", name: "CATCH"}],
    previousStatement: null,
    nextStatement: null,
    colour: 120,
    tooltip: "Führt den oberen Teil aus. Bei einem Fehler läuft der untere Teil. Die Meldung steht in „Letzte Fehlermeldung“."
});
definitions.push({
    type: "winctrl_retry",
    message0: "Wiederhole bei Fehler %1 höchstens %2 Mal Pause %3 Sekunden",
    args0: [
        {type: "input_statement", name: "DO"},
        {type: "field_number", name: "TIMES", value: 3, min: 1, max: 100, precision: 1},
        {type: "field_number", name: "SECONDS", value: 1, min: 0, max: 3600}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 120,
    tooltip: "Versucht den Ablauf mehrmals. Zwischen den Versuchen wartet der Block die Pause ab."
});
definitions.push({
    type: "winctrl_error_message",
    message0: "Letzte Fehlermeldung",
    output: "String",
    colour: 210,
    tooltip: "Meldung des letzten abgefangenen Fehlers."
});
definitions.push({
    type: "winctrl_notify",
    message0: "Benachrichtigung Typ %1 Titel %2 Text %3 Dauer %4 s Größe %5 Position %6 Stil %7 Balken %8 Text zentrieren %9 Vollbild %10",
    args0: [
        {type: "field_dropdown", name: "TYPE", options: [["Windows intern", "windows"], ["Popup-Fenster", "popup"]]},
        {type: "field_input", name: "TITLE", text: "WinCtrl"},
        {type: "field_input", name: "MESSAGE", text: "Fertig"},
        {type: "field_number", name: "DURATION", value: 5, min: 1, max: 600, precision: 1},
        {type: "field_input", name: "SIZE", text: "380,120"},
        {type: "field_dropdown", name: "POSITION", options: [["Oben rechts", "top_right"], ["Oben links", "top_left"], ["Unten rechts", "bottom_right"], ["Unten links", "bottom_left"], ["Mitte", "center"]]},
        {type: "field_dropdown", name: "STYLE", options: [["Dunkel", "dark"], ["Hell", "light"], ["Blau", "blue"]]},
        {type: "field_dropdown", name: "BAR", options: [["An", "on"], ["Aus", "off"]]},
        {type: "field_dropdown", name: "CENTER", options: [["Aus", "off"], ["An", "on"]]},
        {type: "field_dropdown", name: "FULLSCREEN", options: [["Aus", "off"], ["An", "on"]]}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 45,
    tooltip: "Windows intern: zeigt eine Windows-Benachrichtigung (Toast). Popup-Fenster: eigenes Fenster, das nach der Dauer oder per × schließt. " +
        "Der Block wartet, bis das Popup zu ist. Dauer, Größe (Breite,Höhe in Pixeln), Position, Stil, Balken, Text zentrieren und Vollbild gelten nur für das Popup. " +
        "Text zentrieren gilt nur für den Text, nicht für den Titel. Vollbild deckt den ganzen Hauptbildschirm ab und ignoriert Größe und Position."
});
definitions.push({
    type: "winctrl_mouse_click_at",
    message0: "Maus bewegen zu X,Y %1 und klicken %2",
    args0: [
        {type: "field_input", name: "VALUE", text: "500,400"},
        {type: "field_dropdown", name: "BUTTON", options: [["Links", "left"], ["Rechts", "right"], ["Doppelklick", "double"], ["Mitte", "middle"]]}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 260,
    tooltip: "Bewegt die Maus zu X,Y und klickt dort."
});
function imageArgs() {
    return [
        {type: "field_input", name: "IMAGE", text: "%LOCALAPPDATA%\\WinCtrl\\data\\images\\vorlage.png"},
        {type: "field_dropdown", name: "SCREEN", options: [["Alle Monitore", "all"], ["Hauptmonitor", "primary"], ["Zweiter Monitor", "secondary"]]},
        {type: "field_number", name: "CONFIDENCE", value: 0.9, min: 0.1, max: 1, precision: 2}
    ];
}
const IMAGE_TOOLTIP = "Referenzbild (.png, .jpg oder .bmp). Am besten mit dem Assistenten aufnehmen: Block auswählen, dann ein Rechteck um das Motiv aufziehen.";
definitions.push({
    type: "winctrl_image_exists",
    message0: "Bild gefunden %1 Bildschirm %2 Konfidenz %3",
    args0: imageArgs(),
    output: "Boolean",
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_image_position",
    message0: "Position von Bild (X,Y) %1 Bildschirm %2 Konfidenz %3",
    args0: imageArgs(),
    output: "String",
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_wait_image",
    message0: "Warten bis Bild erscheint %1 Bildschirm %2 Konfidenz %3 maximal %4 Sekunden",
    args0: [...imageArgs(), {type: "field_number", name: "SECONDS", value: 10, min: 0, max: 7200}],
    previousStatement: null,
    nextStatement: null,
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_click_image",
    message0: "Auf Bild klicken %1 Bildschirm %2 Konfidenz %3 Maustaste %4",
    args0: [...imageArgs(), {type: "field_dropdown", name: "BUTTON", options: [["Links", "left"], ["Rechts", "right"], ["Doppelklick", "double"], ["Mitte", "middle"]]}],
    previousStatement: null,
    nextStatement: null,
    colour: 260,
    tooltip: IMAGE_TOOLTIP
});

// Value variants: every text or number field that often comes from a variable,
// parameter or query also exists as a block with an input_value.
function valueAction(type, label, color, names) {
    definitions.push({
        type: "winctrl_" + type + "_value",
        message0: label + names.map((_, i) => ` %${i + 1}`).join(""),
        args0: names.map(name => ({type: "input_value", name})),
        previousStatement: null,
        nextStatement: null,
        colour: color,
        tooltip: "Nimmt einen Wertblock an, z. B. Variable, Parameter, Text oder Abfrage."
    });
}
valueAction("focus_window", "Fenster fokussieren", 160, ["VALUE"]);
valueAction("close_window", "Fenster schließen", 160, ["VALUE"]);
valueAction("minimize_window", "Fenster minimieren", 160, ["VALUE"]);
valueAction("maximize_window", "Fenster maximieren", 160, ["VALUE"]);
valueAction("wait_window", "Warten bis Fenster existiert", 290, ["VALUE"]);
valueAction("move_window", "Fenster verschieben nach X,Y", 160, ["VALUE", "POS"]);
valueAction("resize_window", "Fenster Größe ändern auf Breite,Höhe", 160, ["VALUE", "SIZE"]);
valueAction("start_app", "Programm starten", 160, ["VALUE"]);
valueAction("start_app_hidden", "Programm unsichtbar starten", 160, ["VALUE"]);
valueAction("start_store_app", "Store-App starten", 160, ["VALUE"]);
valueAction("open_url", "Webseite öffnen", 160, ["VALUE"]);
valueAction("type_text", "Text tippen", 20, ["VALUE"]);
valueAction("set_clipboard", "Text in Zwischenablage kopieren", 20, ["VALUE"]);
valueAction("press_key", "Taste drücken", 20, ["VALUE"]);
definitions.push({
    type: "winctrl_press_key_choice",
    message0: "Taste drücken %1",
    args0: [{
        type: "field_dropdown",
        name: "VALUE",
        options: [
            ["Enter", "enter"], ["Leertaste", "space"], ["Tab", "tab"], ["Escape", "esc"],
            ["Rücktaste", "backspace"], ["Entf", "delete"], ["Einfügen", "insert"],
            ["Pos1", "home"], ["Ende", "end"], ["Bild auf", "pageup"], ["Bild ab", "pagedown"],
            ["Pfeil hoch", "up"], ["Pfeil runter", "down"], ["Pfeil links", "left"], ["Pfeil rechts", "right"],
            ["Feststelltaste", "capslock"],
            ["F1", "f1"], ["F2", "f2"], ["F3", "f3"], ["F4", "f4"], ["F5", "f5"], ["F6", "f6"],
            ["F7", "f7"], ["F8", "f8"], ["F9", "f9"], ["F10", "f10"], ["F11", "f11"], ["F12", "f12"]
        ]
    }],
    previousStatement: null,
    nextStatement: null,
    colour: 20,
    searchLabel: "Taste drücken (Auswahl)",
    tooltip: "Drückt eine ausgewählte Taste, z. B. Enter, Pfeil runter oder F5. Für freie Tastennamen den Block mit Wert nehmen."
});
valueAction("hotkey", "Tastenkombination", 20, ["VALUE"]);
const HOTKEY_MODIFIERS = [["Strg", "ctrl"], ["Shift", "shift"], ["Alt", "alt"], ["Win", "win"]];
const HOTKEY_MODIFIERS_SECOND = [["Shift", "shift"], ["Strg", "ctrl"], ["Alt", "alt"], ["Win", "win"]];
const HOTKEY_KEYS = [
    ["A", "a"], ["B", "b"], ["C", "c"], ["D", "d"], ["E", "e"], ["F", "f"], ["G", "g"],
    ["H", "h"], ["I", "i"], ["J", "j"], ["K", "k"], ["L", "l"], ["M", "m"], ["N", "n"],
    ["O", "o"], ["P", "p"], ["Q", "q"], ["R", "r"], ["S", "s"], ["T", "t"], ["U", "u"],
    ["V", "v"], ["W", "w"], ["X", "x"], ["Y", "y"], ["Z", "z"],
    ["0", "0"], ["1", "1"], ["2", "2"], ["3", "3"], ["4", "4"],
    ["5", "5"], ["6", "6"], ["7", "7"], ["8", "8"], ["9", "9"],
    ["F1", "f1"], ["F2", "f2"], ["F3", "f3"], ["F4", "f4"], ["F5", "f5"], ["F6", "f6"],
    ["F7", "f7"], ["F8", "f8"], ["F9", "f9"], ["F10", "f10"], ["F11", "f11"], ["F12", "f12"],
    ["Tab", "tab"], ["Enter", "enter"], ["Leertaste", "space"], ["Escape", "esc"],
    ["Rücktaste", "backspace"], ["Entf", "delete"], ["Einfügen", "insert"],
    ["Pos1", "home"], ["Ende", "end"], ["Bild auf", "pageup"], ["Bild ab", "pagedown"],
    ["Pfeil hoch", "up"], ["Pfeil runter", "down"], ["Pfeil links", "left"], ["Pfeil rechts", "right"]
];
const hotkeyKeys = first => [...first, ...HOTKEY_KEYS.filter(([, value]) => !first.some(([, head]) => head === value))];
definitions.push({
    type: "winctrl_hotkey_two",
    message0: "Tastenkombination %1 + %2",
    args0: [
        {type: "field_dropdown", name: "KEY1", options: HOTKEY_MODIFIERS},
        {type: "field_dropdown", name: "KEY2", options: hotkeyKeys([["S", "s"], ["C", "c"], ["V", "v"], ["X", "x"]])}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 20,
    searchLabel: "Tastenkombination (2 Tasten)",
    tooltip: "Drückt zwei Tasten zusammen, z. B. Strg + S. Die erste Taste ist eine Zusatztaste."
});
definitions.push({
    type: "winctrl_hotkey_three",
    message0: "Tastenkombination %1 + %2 + %3",
    args0: [
        {type: "field_dropdown", name: "KEY1", options: HOTKEY_MODIFIERS},
        {type: "field_dropdown", name: "KEY2", options: HOTKEY_MODIFIERS_SECOND},
        {type: "field_dropdown", name: "KEY3", options: hotkeyKeys([["Esc", "esc"]])}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 20,
    searchLabel: "Tastenkombination (3 Tasten)",
    tooltip: "Drückt drei Tasten zusammen, z. B. Strg + Shift + Esc. Die ersten zwei Tasten sind Zusatztasten."
});
valueAction("mouse_move", "Maus bewegen zu X,Y", 260, ["VALUE"]);
valueAction("mouse_drag", "Mit linker Taste ziehen zu X,Y", 260, ["VALUE"]);
definitions.push({
    type: "winctrl_scroll_value",
    message0: "Maus scrollen %1 %2",
    args0: [
        {type: "field_dropdown", name: "DIRECTION", options: [["Hoch", "up"], ["Runter", "down"]]},
        {type: "input_value", name: "VALUE"}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 260,
    tooltip: "Scrollt die Maus nach oben oder unten. Der Wert ist die Stärke, z. B. 3."
});
valueAction("wait", "Warte Sekunden", 290, ["VALUE"]);
valueAction("volume", "Lautstärke setzen in %", 120, ["VALUE"]);

// Default text for the shadow block in each value input. Empty defaults get no shadow.
const VALUE_SHADOWS = {
    winctrl_log: {TEXT: "Mein Logeintrag"},
    winctrl_focus_window_value: {VALUE: "Editor"},
    winctrl_close_window_value: {VALUE: "Editor"},
    winctrl_minimize_window_value: {VALUE: "Editor"},
    winctrl_maximize_window_value: {VALUE: "Editor"},
    winctrl_wait_window_value: {VALUE: "Editor"},
    winctrl_window_exists_value: {VALUE: "Editor"},
    winctrl_move_window_value: {VALUE: "Editor", POS: "100,100"},
    winctrl_resize_window_value: {VALUE: "Editor", SIZE: "800,600"},
    winctrl_window_bounds_value: {VALUE: "Editor"},
    winctrl_process_running_value: {VALUE: "notepad.exe"},
    winctrl_if_process_value: {VALUE: "notepad.exe"},
    winctrl_wait_text_value: {VALUE: "OK"},
    winctrl_click_text_value: {VALUE: "OK"},
    winctrl_start_app_value: {VALUE: "notepad.exe"},
    winctrl_start_app_hidden_value: {VALUE: "powershell -NoProfile -File C:\\Skripte\\skript.ps1"},
    winctrl_open_url_value: {VALUE: "https://example.com"},
    winctrl_type_text_value: {VALUE: "Hallo"},
    winctrl_set_clipboard_value: {VALUE: "Hallo Welt"},
    winctrl_paste_text_value: {TEXT: "Hallo Welt"},
    winctrl_press_key_value: {VALUE: "enter"},
    winctrl_hotkey_value: {VALUE: "ctrl+s"},
    winctrl_mouse_move_value: {VALUE: "500,400"},
    winctrl_mouse_drag_value: {VALUE: "700,400"},
    winctrl_mouse_click_at_value: {VALUE: "500,400"},
    winctrl_scroll_value: {VALUE: "3"},
    winctrl_wait_value: {VALUE: "1"},
    winctrl_volume_value: {VALUE: "50"},
    winctrl_file_exists_value: {VALUE: "C:\\Windows\\notepad.exe"},
    winctrl_return_value: {TEXT: "OK"},
    winctrl_notify_value: {TITLE: "WinCtrl", MESSAGE: "Fertig"},
    winctrl_screenshot_value: {VALUE: "%USERPROFILE%\\Pictures\\WinCtrl\\screenshot.png"},
    winctrl_image_exists_value: {IMAGE: "%LOCALAPPDATA%\\WinCtrl\\data\\images\\vorlage.png"},
    winctrl_image_position_value: {IMAGE: "%LOCALAPPDATA%\\WinCtrl\\data\\images\\vorlage.png"},
    winctrl_wait_image_value: {IMAGE: "%LOCALAPPDATA%\\WinCtrl\\data\\images\\vorlage.png"},
    winctrl_click_image_value: {IMAGE: "%LOCALAPPDATA%\\WinCtrl\\data\\images\\vorlage.png"}
};

// One colour per toolbox category. Hidden legacy blocks get the colour of their
// value variant, so saved plans look the same as new plans.
const GROUP_COLOURS = {
    WinCtrl: 60,
    Logik: 210,
    Schleifen: 120,
    Variablen: 330,
    Werte: 150,
    Fenster: 240,
    Programme: 270,
    "Eingabe & Maus": 30,
    Bilderkennung: 300,
    OCR: 180,
    Medien: 90,
    System: 0
};

function applyGroupColours() {
    const byType = new Map(definitions.map(d => [d.type, d]));
    for (const category of toolbox.contents) {
        const colour = GROUP_COLOURS[category.name];
        if (colour === undefined) continue;
        for (const item of category.contents || []) {
            const def = byType.get(item.type);
            if (!def) continue;
            def.colour = colour;
            const base = byType.get(item.type.replace(/_value$/, "")) || byType.get(item.type + "_value");
            if (base) base.colour = colour;
        }
    }
    for (const type of ["math_number", "math_arithmetic", "text"]) {
        const builtin = Blockly.Blocks[type];
        if (!builtin) continue;
        const init = builtin.init;
        builtin.init = function() {
            init.call(this);
            this.setColour(GROUP_COLOURS.Werte);
        };
    }
}

function addPcShutdownToggle() {
    const definition = Blockly.Blocks["winctrl_shutdown_pc"];
    if (!definition) return;
    const init = definition.init;
    definition.init = function() {
        init.call(this);
        const delayRow = () => this.inputList.find(input => input.fieldRow.some(field => field.name === "DELAY"));
        const update = value => {
            const raw = value !== undefined ? value : this.getFieldValue("NOW");
            const now = String(raw).toUpperCase() === "TRUE";
            const row = delayRow();
            if (row) row.setVisible(!now);
            if (this.rendered) this.queueRender();
        };
        const field = this.getField("NOW");
        if (field) {
            const validator = field.getValidator();
            field.setValidator(value => {
                const result = validator ? validator.call(field, value) : value;
                update(result);
                return result;
            });
        }
        update();
    };
}

function addValueShadows() {
    for (const [type, inputs] of Object.entries(VALUE_SHADOWS)) {
        const definition = Blockly.Blocks[type];
        if (!definition) continue;
        const init = definition.init;
        definition.init = function() {
            init.call(this);
            for (const [name, text] of Object.entries(inputs)) {
                const connection = this.getInput(name)?.connection;
                if (connection && !connection.getShadowState()) {
                    connection.setShadowState({type: "text", fields: {TEXT: text}});
                }
            }
        };
    }
}

definitions.push({type:"winctrl_window_exists_value",message0:"Fenster vorhanden %1",args0:[{type:"input_value",name:"VALUE"}],output:"Boolean",colour:210});
definitions.push({type:"winctrl_process_running_value",message0:"Prozess läuft %1",args0:[{type:"input_value",name:"VALUE"}],output:"Boolean",colour:210});
definitions.push({type:"winctrl_window_bounds_value",message0:"Fensterposition und -größe (X,Y,B,H) %1",args0:[{type:"input_value",name:"VALUE"}],output:"String",colour:160,tooltip:"Liefert X,Y,Breite,Höhe des Fensters als Text, z.B. für eine Variable."});
definitions.push({type:"winctrl_file_exists_value",message0:"Datei vorhanden %1",args0:[{type:"input_value",name:"VALUE"}],output:"Boolean",colour:210});
definitions.push({type:"winctrl_if_process_value",message0:"Wenn Prozess läuft %1",args0:[{type:"input_value",name:"VALUE"}],message1:"dann %1",args1:[{type:"input_statement",name:"DO"}],message2:"sonst %1",args2:[{type:"input_statement",name:"ELSE"}],previousStatement:null,nextStatement:null,colour:210});
definitions.push({
    type: "winctrl_mouse_click_at_value",
    message0: "Maus bewegen zu X,Y %1 und klicken %2",
    args0: [
        {type: "input_value", name: "VALUE"},
        {type: "field_dropdown", name: "BUTTON", options: [["Links", "left"], ["Rechts", "right"], ["Doppelklick", "double"], ["Mitte", "middle"]]}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 260,
    tooltip: "Bewegt die Maus zu X,Y aus einem Wertblock und klickt dort."
});

definitions.push({
    type: "winctrl_notify_value",
    message0: "Benachrichtigung Typ %1 Titel %2 Text %3 Dauer %4 s Größe %5 Position %6 Stil %7 Balken %8 Text zentrieren %9 Vollbild %10",
    args0: [
        {type: "field_dropdown", name: "TYPE", options: [["Windows intern", "windows"], ["Popup-Fenster", "popup"]]},
        {type: "input_value", name: "TITLE"},
        {type: "input_value", name: "MESSAGE"},
        {type: "field_number", name: "DURATION", value: 5, min: 1, max: 600, precision: 1},
        {type: "field_input", name: "SIZE", text: "380,120"},
        {type: "field_dropdown", name: "POSITION", options: [["Oben rechts", "top_right"], ["Oben links", "top_left"], ["Unten rechts", "bottom_right"], ["Unten links", "bottom_left"], ["Mitte", "center"]]},
        {type: "field_dropdown", name: "STYLE", options: [["Dunkel", "dark"], ["Hell", "light"], ["Blau", "blue"]]},
        {type: "field_dropdown", name: "BAR", options: [["An", "on"], ["Aus", "off"]]},
        {type: "field_dropdown", name: "CENTER", options: [["Aus", "off"], ["An", "on"]]},
        {type: "field_dropdown", name: "FULLSCREEN", options: [["Aus", "off"], ["An", "on"]]}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 45,
    tooltip: "Wie „Benachrichtigung“, nimmt aber Titel und Text als Wertblock an. Alle anderen Einstellungen bleiben fest."
});

definitions.push({
    type: "winctrl_screenshot_value",
    message0: "Screenshot speichern unter %1 Bildschirm %2 Bereich %3",
    args0: [
        {type: "input_value", name: "VALUE"},
        {type: "field_dropdown", name: "SCREEN", options: [["Alle Monitore", "all"], ["Hauptmonitor", "primary"], ["Zweiter Monitor", "secondary"]]},
        {type: "input_value", name: "AREA"}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 200,
    tooltip: "Wie „Screenshot speichern“, nimmt aber Pfad und Bereich (links,oben,rechts,unten) als Wertblock an."
});

function ocrValueArgs() {
    return [{type: "input_value", name: "AREA"}, ...ocrArgs().slice(1)];
}
definitions.push({
    type: "winctrl_read_text_value",
    message0: "Text lesen Bereich %1 Bildschirm %2 Sprache %3",
    args0: ocrValueArgs(),
    output: "String",
    colour: 190,
    tooltip: OCR_TOOLTIP
});
definitions.push({
    type: "winctrl_wait_text_value",
    message0: "Warten bis Text erscheint %1 Bereich %2 Bildschirm %3 Sprache %4 maximal %5 Sekunden",
    args0: [{type: "input_value", name: "VALUE"}, ...ocrArgs(), {type: "field_number", name: "SECONDS", value: 10, min: 0, max: 7200}],
    previousStatement: null,
    nextStatement: null,
    colour: 190,
    tooltip: OCR_TOOLTIP
});
definitions.push({
    type: "winctrl_click_text_value",
    message0: "Auf Text klicken %1 Bereich %2 Bildschirm %3 Sprache %4 Maustaste %5",
    args0: [{type: "input_value", name: "VALUE"}, ...ocrArgs(), {type: "field_dropdown", name: "BUTTON", options: [["Links", "left"], ["Rechts", "right"], ["Doppelklick", "double"], ["Mitte", "middle"]]}],
    previousStatement: null,
    nextStatement: null,
    colour: 260,
    tooltip: OCR_TOOLTIP
});

function imageValueArgs() {
    return [{type: "input_value", name: "IMAGE"}, ...imageArgs().slice(1)];
}
definitions.push({
    type: "winctrl_image_exists_value",
    message0: "Bild gefunden %1 Bildschirm %2 Konfidenz %3",
    args0: imageValueArgs(),
    output: "Boolean",
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_image_position_value",
    message0: "Position von Bild (X,Y) %1 Bildschirm %2 Konfidenz %3",
    args0: imageValueArgs(),
    output: "String",
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_wait_image_value",
    message0: "Warten bis Bild erscheint %1 Bildschirm %2 Konfidenz %3 maximal %4 Sekunden",
    args0: [...imageValueArgs(), {type: "field_number", name: "SECONDS", value: 10, min: 0, max: 7200}],
    previousStatement: null,
    nextStatement: null,
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_click_image_value",
    message0: "Auf Bild klicken %1 Bildschirm %2 Konfidenz %3 Maustaste %4",
    args0: [...imageValueArgs(), {type: "field_dropdown", name: "BUTTON", options: [["Links", "left"], ["Rechts", "right"], ["Doppelklick", "double"], ["Mitte", "middle"]]}],
    previousStatement: null,
    nextStatement: null,
    colour: 260,
    tooltip: IMAGE_TOOLTIP
});

// Editor wizards: read mouse coordinates and window titles for the selected block.
const wizardPointBlocks = new Set([
    "winctrl_mouse_move", "winctrl_mouse_drag", "winctrl_mouse_click_at",
    "winctrl_mouse_move_value", "winctrl_mouse_drag_value", "winctrl_mouse_click_at_value"
]);
const wizardWindowBlocks = new Set([
    "winctrl_focus_window", "winctrl_close_window", "winctrl_minimize_window",
    "winctrl_maximize_window", "winctrl_wait_window", "winctrl_window_exists",
    "winctrl_move_window", "winctrl_resize_window", "winctrl_window_bounds",
    "winctrl_focus_window_value", "winctrl_close_window_value", "winctrl_minimize_window_value",
    "winctrl_maximize_window_value", "winctrl_wait_window_value", "winctrl_window_exists_value",
    "winctrl_move_window_value", "winctrl_resize_window_value", "winctrl_window_bounds_value"
]);
const wizardImageBlocks = new Set([
    "winctrl_image_exists", "winctrl_image_position", "winctrl_wait_image", "winctrl_click_image",
    "winctrl_image_exists_value", "winctrl_image_position_value", "winctrl_wait_image_value", "winctrl_click_image_value"
]);
const wizardAreaBlocks = new Set([
    "winctrl_read_text", "winctrl_wait_text", "winctrl_click_text", "winctrl_screenshot",
    "winctrl_read_text_value", "winctrl_wait_text_value", "winctrl_click_text_value", "winctrl_screenshot_value"
]);
let wizardBlockId = null;
let wizardTimer = null;
let wizardDismissed = null;
let wizardCapture = null;

function wizardSelectedBlock() {
    return (typeof Blockly !== "undefined" && Blockly.getSelected) ? Blockly.getSelected() : null;
}

function wizardKind(block) {
    if (!block) return null;
    if (wizardPointBlocks.has(block.type)) return "point";
    if (wizardWindowBlocks.has(block.type)) return "window";
    if (wizardImageBlocks.has(block.type)) return "image";
    if (wizardAreaBlocks.has(block.type)) return "area";
    return null;
}

function fillSelectedField(value, blockId, fieldName="VALUE") {
    const block = wizardSelectedBlock();
    if (!block || (blockId && block.id !== blockId)) {
        return notify("Blockauswahl hat sich geändert. Wert nicht übernommen.", {kind: "warning"});
    }
    const field = block.getField(fieldName);
    if (field) {
        field.setValue(String(value));
        return notify("Wert übernommen: " + value, {kind: "success"});
    }
    const connection = block.getInput(fieldName)?.connection;
    if (!connection) return notify("Dieser Block hat kein passendes Feld.", {kind: "error"});
    const target = connection.targetBlock();
    if (target && !target.isShadow()) {
        return notify("Dieses Feld ist mit einem Wertblock verbunden. Wert nicht übernommen.", {kind: "warning"});
    }
    connection.setShadowState({type: "text", fields: {TEXT: String(value)}});
    notify("Wert übernommen: " + value, {kind: "success"});
}

function stopWizardTimer() {
    if (wizardTimer) { clearInterval(wizardTimer); wizardTimer = null; }
}

function cancelWizardCapture(showNotice = false) {
    const cap = wizardCapture;
    if (!cap) return;
    wizardCapture = null;
    cap.cancelled = true;
    try { cap.controller.abort(); } catch (e) { /* already done */ }
    api("/api/wizard/cancel", jsonRequest("POST", {})).catch(() => {});
    if (cap.cancelBtn) cap.cancelBtn.remove();
    if (cap.btn && cap.btn.isConnected) { cap.btn.disabled = false; cap.btn.textContent = cap.label; }
    if (showNotice) notify("Aufnahme abgebrochen.", {kind: "info"});
}

function closeWizard() {
    cancelWizardCapture();
    stopWizardTimer();
    wizardDismissed = wizardBlockId;
    const bar = document.getElementById("wizardBar");
    if (bar) bar.hidden = true;
    try {
        const selected = Blockly.getSelected ? Blockly.getSelected() : Blockly.selected;
        if (selected && selected.unselect) selected.unselect();
    } catch (e) { /* selection is optional */ }
}

document.addEventListener("keydown", e => {
    if (e.key === "Escape" && wizardCapture) {
        e.preventDefault();
        cancelWizardCapture(true);
    }
    if ((e.ctrlKey || e.metaKey) && !e.altKey) {
        const key = e.key.toLowerCase();
        if (key === "s") {
            e.preventDefault();
            const saveBtn = document.getElementById("saveBtn");
            if (saveBtn && !saveBtn.disabled) saveBlockly(saveBtn);
        } else if (e.key === "Enter") {
            e.preventDefault();
            const runBtn = document.getElementById("toggleRunBtn");
            if (runBtn && !runBtn.disabled) handlePlayStop(runBtn);
        }
    }
});

async function runCapture(btn, blockId, url, failPrefix, busyText, apply) {
    if (wizardCapture) cancelWizardCapture();
    const label = btn.textContent;
    const controller = new AbortController();
    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.textContent = "Abbrechen (Esc)";
    cancelBtn.onclick = () => cancelWizardCapture(true);
    const cap = {controller, btn, label, cancelBtn, cancelled: false};
    wizardCapture = cap;
    btn.disabled = true;
    btn.textContent = busyText;
    document.getElementById("wizardActions").append(cancelBtn);
    try {
        const res = await api(url, {...jsonRequest("POST", {}), signal: controller.signal});
        if (!cap.cancelled) apply(res, blockId);
    } catch (e) {
        if (!cap.cancelled) notify(failPrefix + e.message, {kind: "error"});
    } finally {
        if (wizardCapture === cap) wizardCapture = null;
        cancelBtn.remove();
        if (btn.isConnected) { btn.disabled = false; btn.textContent = label; }
    }
}

function capturePointer(btn, blockId) {
    return runCapture(btn, blockId, "/api/wizard/pointer/capture", "Position nicht aufgenommen: ", "Position wählen …",
        (p, id) => fillSelectedField(`${p.x},${p.y}`, id));
}

function captureReference(btn, blockId) {
    return runCapture(btn, blockId, "/api/wizard/image/capture", "Referenzbild nicht aufgenommen: ", "Rechteck aufziehen …",
        (res, id) => fillSelectedField(res.path, id, "IMAGE"));
}

function captureArea(btn, blockId) {
    return runCapture(btn, blockId, "/api/wizard/area/capture", "Bereich nicht aufgenommen: ", "Bereich aufziehen …",
        (res, id) => fillSelectedField(res.area, id, "AREA"));
}

async function showTemplatePicker(blockId) {
    const actions = document.getElementById("wizardActions");
    const select = document.createElement("select");
    select.setAttribute("aria-label", "Gespeicherte Vorlage");
    select.append(new Option("Lade Vorlagen …", ""));
    const preview = document.createElement("img");
    preview.alt = "Vorschau";
    preview.style.cssText = "height:40px;max-width:140px;border:1px solid #cbd5e1;border-radius:4px;object-fit:contain";
    preview.hidden = true;
    const use = document.createElement("button");
    use.textContent = "Vorlage verwenden";
    const del = document.createElement("button");
    del.textContent = "Löschen";
    del.className = "danger";
    let templates = [];
    const current = () => templates.find(t => t.name === select.value);
    const update = () => {
        const t = current();
        if (t) {
            preview.src = "/api/wizard/images/" + encodeURIComponent(t.name);
            preview.hidden = false;
        } else {
            preview.hidden = true;
        }
    };
    use.onclick = () => { const t = current(); if (t) fillSelectedField(t.path, blockId, "IMAGE"); };
    del.onclick = async () => {
        const t = current();
        if (!t) return;
        try {
            await api("/api/wizard/images/" + encodeURIComponent(t.name), {method: "DELETE"});
            notify("Vorlage gelöscht: " + t.name, {kind: "success"});
            await load();
        } catch (e) {
            notify("Vorlage nicht gelöscht: " + e.message, {kind: "error"});
        }
    };
    select.onchange = update;
    const load = async () => {
        try {
            const res = await api("/api/wizard/images");
            templates = res.images || [];
            select.replaceChildren();
            if (!templates.length) select.append(new Option("Keine Vorlagen gespeichert", ""));
            for (const t of templates) select.append(new Option(t.name, t.name));
        } catch (e) {
            select.replaceChildren(new Option("Vorlagen nicht verfügbar", ""));
        }
        update();
    };
    actions.append(select, use, del, preview);
    await load();
}

async function showWindowPicker(blockId) {
    const actions = document.getElementById("wizardActions");
    const select = document.createElement("select");
    select.setAttribute("aria-label", "Offenes Fenster");
    select.append(new Option("Lade Fenster …", ""));
    const use = document.createElement("button");
    use.textContent = "Titel übernehmen";
    use.onclick = () => { if (select.value) fillSelectedField(select.value, blockId); };
    actions.replaceChildren(select, use);
    try {
        const res = await api("/api/wizard/windows");
        const titles = res.titles || [];
        select.replaceChildren();
        if (!titles.length) select.append(new Option("Keine Fenster gefunden", ""));
        for (const title of titles) select.append(new Option(title, title));
    } catch (e) {
        actions.replaceChildren();
        notify("Fensterliste nicht verfügbar: " + e.message, {kind: "error"});
    }
}

function updateWizard() {
    const bar = document.getElementById("wizardBar");
    if (!bar) return;
    if (wizardCapture) cancelWizardCapture();
    stopWizardTimer();
    const block = wizardSelectedBlock();
    const kind = wizardKind(block);
    if (!kind) {
        wizardBlockId = null;
        wizardDismissed = null;
        bar.hidden = true;
        return;
    }
    if (block.id === wizardDismissed) {
        bar.hidden = true;
        return;
    }
    wizardDismissed = null;
    wizardBlockId = block.id;
    bar.hidden = false;
    const title = document.getElementById("wizardTitle");
    const info = document.getElementById("wizardInfo");
    const actions = document.getElementById("wizardActions");
    const live = document.createElement("span");
    actions.replaceChildren();
    info.replaceChildren();
    if (kind === "point") {
        title.textContent = "Assistent: Mausposition";
        info.append("WinCtrl zeigt den Bildschirm im Vollbild. Maus auf die Zielstelle bewegen, Zoom nutzen, dann klicken. Esc bricht ab. ", live);
        const btn = document.createElement("button");
        btn.textContent = "Position mit Maus wählen";
        btn.onclick = () => capturePointer(btn, wizardBlockId);
        actions.append(btn);
        const tick = async () => {
            try {
                const p = await api("/api/wizard/pointer");
                live.textContent = `Aktuell: X=${p.x}, Y=${p.y}`;
            } catch (e) {
                live.textContent = "";
            }
        };
        tick();
        wizardTimer = setInterval(tick, 400);
    } else if (kind === "image") {
        title.textContent = "Assistent: Bilderkennung";
        info.textContent = "Referenzbild aufnehmen: „Referenzbild aufnehmen“ klicken und im Vollbild ein Rechteck um das Motiv aufziehen. Das Bild wird automatisch gespeichert.";
        const btn = document.createElement("button");
        btn.textContent = "Referenzbild aufnehmen";
        btn.onclick = () => captureReference(btn, wizardBlockId);
        const pick = document.createElement("button");
        pick.textContent = "Gespeicherte Vorlage wählen";
        pick.onclick = () => showTemplatePicker(wizardBlockId);
        actions.append(btn, pick);
    } else if (kind === "area") {
        title.textContent = "Assistent: Bereich";
        info.textContent = "„Bereich aufziehen“ klicken und im Vollbild ein Rechteck aufziehen. Leeres Bereichsfeld = ganzer Bildschirm.";
        const pick = document.createElement("button");
        pick.textContent = "Bereich aufziehen (Vollbild)";
        pick.onclick = () => captureArea(pick, wizardBlockId);
        const clear = document.createElement("button");
        clear.textContent = "Bereich leeren (ganzer Bildschirm)";
        clear.onclick = () => fillSelectedField("", wizardBlockId, "AREA");
        actions.append(pick, clear);
    } else {
        title.textContent = "Assistent: Fenstertitel";
        info.textContent = "Der Titel wird als „enthält“ verglichen. Ein Stück des Titels reicht.";
        const btn = document.createElement("button");
        btn.textContent = "Offene Fenster anzeigen";
        btn.onclick = () => showWindowPicker(wizardBlockId);
        actions.append(btn);
    }
}

const BUILTIN_SEARCH = {
    controls_if: {label: "Wenn ... dann ... sonst", category: "Logik", terms: "Bedingung falls"},
    logic_compare: {label: "Vergleich", category: "Logik", terms: "gleich ungleich kleiner größer"},
    logic_operation: {label: "und / oder", category: "Logik", terms: "Verknüpfung"},
    logic_negate: {label: "nicht", category: "Logik", terms: "Negation umkehren"},
    logic_boolean: {label: "wahr / falsch", category: "Logik", terms: "Wahrheitswert"},
    controls_repeat_ext: {label: "Wiederhole ... mal", category: "Schleifen", terms: "Schleife wiederholen"},
    controls_whileUntil: {label: "Wiederhole solange / bis", category: "Schleifen", terms: "Schleife Bedingung"},
    controls_flow_statements: {label: "Schleife abbrechen / weiter", category: "Schleifen", terms: "break continue"},
    math_number: {label: "Zahl", category: "Werte", terms: "Zahlenwert"},
    math_arithmetic: {label: "Rechenoperation", category: "Werte", terms: "plus minus mal geteilt rechnen"},
    text: {label: "Text", category: "Werte", terms: "Textblock"},
    variables_set: {label: "Variable setzen", category: "Variablen", terms: "Variable speichern"},
    variables_get: {label: "Variable lesen", category: "Variablen", terms: "Variable Wert"},
    math_change: {label: "Variable erhöhen", category: "Variablen", terms: "Variable ändern addieren"}
};

function searchNorm(text) {
    return String(text).toLocaleLowerCase("de").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

function blockSearchEntries() {
    const defsByType = new Map(definitions.map(d => [d.type, d]));
    const entries = [], seen = new Set();
    const add = (type, category) => {
        if (seen.has(type)) return;
        seen.add(type);
        const def = defsByType.get(type);
        const builtin = BUILTIN_SEARCH[type];
        if (!def && !builtin) return;
        const label = def
            ? String(def.searchLabel || def.message0 || type).replace(/%\d+/g, "").replace(/\s+/g, " ").trim()
            : builtin.label;
        const terms = def ? (def.tooltip || "") : (builtin.terms || "");
        const categoryName = category || builtin.category;
        entries.push({
            type, label, category: categoryName,
            haystack: searchNorm([label, terms, categoryName, type].join(" "))
        });
    };
    for (const category of toolbox.contents) {
        for (const item of category.contents || []) {
            if (item.kind === "block") add(item.type, category.name);
        }
    }
    for (const type of Object.keys(BUILTIN_SEARCH)) add(type, null);
    return entries;
}

function initBlockSearch() {
    const toolboxDiv = document.querySelector("#blocklyDiv .blocklyToolboxDiv");
    if (!toolboxDiv) return;
    const box = document.createElement("div");
    box.className = "block-search";
    const input = document.createElement("input");
    input.type = "search";
    input.id = "blockSearch";
    input.placeholder = "Block suchen …";
    input.setAttribute("aria-label", "Block suchen");
    input.autocomplete = "off";
    const results = document.createElement("div");
    results.className = "block-search-results";
    results.hidden = true;
    box.append(input, results);
    toolboxDiv.insertBefore(box, toolboxDiv.firstChild);
    let entries = null, offset = 0;
    const hide = () => { results.hidden = true; };
    const addBlock = type => {
        if (!workspace) return;
        const block = workspace.newBlock(type);
        block.initSvg();
        block.render();
        const m = workspace.getMetrics();
        const step = (offset++ % 6) * 24;
        block.moveBy(Math.max(0, m.viewLeft) + 48 + step, Math.max(0, m.viewTop) + 48 + step);
        block.select();
        input.value = "";
        hide();
    };
    const update = () => {
        const tokens = searchNorm(input.value).split(/\s+/).filter(Boolean);
        results.replaceChildren();
        if (!tokens.length) { hide(); return; }
        if (!entries) entries = blockSearchEntries();
        const matches = entries.filter(e => tokens.every(t => e.haystack.includes(t)));
        if (!matches.length) {
            const empty = document.createElement("div");
            empty.className = "block-search-empty";
            empty.textContent = "Kein Block gefunden.";
            results.append(empty);
        } else {
            for (const e of matches) {
                const btn = document.createElement("button");
                btn.type = "button";
                const name = document.createElement("span");
                name.textContent = e.label;
                const category = document.createElement("span");
                category.className = "block-search-cat";
                category.textContent = e.category;
                btn.append(name, category);
                btn.addEventListener("mousedown", ev => ev.preventDefault());
                btn.addEventListener("click", () => addBlock(e.type));
                results.append(btn);
            }
        }
        results.hidden = false;
    };
    input.addEventListener("input", update);
    input.addEventListener("focus", () => { if (input.value.trim()) update(); });
    input.addEventListener("keydown", e => {
        if (e.key === "Escape") { input.value = ""; hide(); e.stopPropagation(); }
        else if (e.key === "Enter") {
            const first = results.querySelector("button");
            if (first) { e.preventDefault(); e.stopPropagation(); first.click(); }
        } else if (e.key === "ArrowDown") {
            const first = results.querySelector("button");
            if (first) { e.preventDefault(); first.focus(); }
        }
    });
    results.addEventListener("keydown", e => {
        const buttons = [...results.querySelectorAll("button")];
        const index = buttons.indexOf(document.activeElement);
        if (e.key === "ArrowDown" && index >= 0 && index < buttons.length - 1) {
            e.preventDefault(); buttons[index + 1].focus();
        } else if (e.key === "ArrowUp") {
            e.preventDefault();
            if (index > 0) buttons[index - 1].focus(); else input.focus();
        } else if (e.key === "Escape") {
            e.preventDefault(); input.focus(); hide();
        }
    });
    document.addEventListener("mousedown", e => { if (!box.contains(e.target)) hide(); });
}

async function initStoreAppBlock() {
    const definition = {
        type: "winctrl_start_store_app",
        message0: "Store-App starten %1",
        args0: [{type: "field_input", name: "VALUE", text: ""}],
        previousStatement: null,
        nextStatement: null,
        colour: 160,
        tooltip: "Startet eine installierte Microsoft-Store-App aus dem Startmenü."
    };
    try {
        const res = await api("/api/store-apps");
        const apps = res.apps || [];
        if (apps.length) {
            const names = {};
            for (const a of apps) names[a.name] = (names[a.name] || 0) + 1;
            definition.args0 = [{type: "field_dropdown", name: "VALUE", options: apps.map(a =>
                [names[a.name] > 1 ? `${a.name} (${a.id.split("!")[0]})` : a.name, a.id])}];
        } else if (res.error) {
            definition.tooltip = "Store-Apps konnten nicht geladen werden: " + res.error + " — AppID eintragen.";
            definition.args0 = [{type: "field_input", name: "VALUE", text: "4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App"}];
        }
    } catch (e) {
        definition.tooltip = "Store-Apps konnten nicht geladen werden: " + e.message + " — AppID eintragen.";
        definition.args0 = [{type: "field_input", name: "VALUE", text: "4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App"}];
    }
    definitions.push(definition);
    const category = toolbox.contents.find(c => c.name === "Programme");
    if (category) category.contents.push({kind: "block", type: definition.type});
}

initStoreAppBlock().finally(init);
