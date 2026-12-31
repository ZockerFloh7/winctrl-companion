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
    message0: "Text einfügen (Wert) %1",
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
action("shutdown_pc", "PC in 10 Sekunden herunterfahren", null, 0);

definitions.push({
    type: "winctrl_log",
    message0: "Logge %1 %2",
    args0: [
        {type: "field_dropdown", name: "LEVEL", options: [["Info", "INFO"], ["Warnung", "WARNING"], ["Fehler", "ERROR"], ["Debug", "DEBUG"]]},
        {type: "field_input", name: "VALUE", text: "Mein Logeintrag"}
    ],
    previousStatement: null,
    nextStatement: null,
    colour: 45
});
definitions.push({
    type: "winctrl_log_value",
    message0: "Logge Wert %1",
    args0: [{type: "input_value", name: "TEXT"}],
    previousStatement: null,
    nextStatement: null,
    colour: 45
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
    message0: "Rückgabewert senden (Wert) %1",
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
    tooltip: "Vollständiger Pfad der zuletzt in dieser Aktion gespeicherten Datei, z. B. für „Rückgabewert senden (Wert)“"
});

const cat = (name, types) => ({kind: "category", name, contents: types.map(type => ({kind: "block", type}))});
const toolbox = {
    kind: "categoryToolbox",
    contents: [
        cat("Start", ["winctrl_when"]),
        cat("Antwort / Log", ["winctrl_return", "winctrl_return_value", "winctrl_log", "winctrl_log_value"]),
        cat("Logik", ["controls_if", "logic_compare", "logic_operation", "logic_negate", "logic_boolean"]),
        cat("Schleifen", ["controls_repeat_ext", "controls_whileUntil"]),
        {kind: "category", name: "Variablen", custom: "VARIABLE"},
        cat("Werte", ["math_number", "math_arithmetic", "text"]),
        cat("Parameter", ["winctrl_param"]),
        cat("Programme", ["winctrl_start_app", "winctrl_start_app_hidden", "winctrl_open_url", "winctrl_focus_window"]),
        cat("Eingabe", ["winctrl_press_key", "winctrl_hotkey", "winctrl_type_text", "winctrl_paste_text", "winctrl_paste_text_value", "winctrl_set_clipboard"]),
        cat("Maus", ["winctrl_mouse_move", "winctrl_mouse_drag", "winctrl_mouse_click", "winctrl_scroll"]),
        cat("Abfragen", ["winctrl_window_exists", "winctrl_file_exists", "winctrl_clipboard"]),
        cat("Bildschirm", ["winctrl_screenshot", "winctrl_screenshot_path"]),
        cat("Bilderkennung", ["winctrl_image_exists", "winctrl_image_position", "winctrl_wait_image", "winctrl_click_image"]),
        cat("OCR", ["winctrl_read_text", "winctrl_wait_text", "winctrl_click_text"]),
        cat("Medien", ["winctrl_media"]),
        cat("System", ["winctrl_wait", "winctrl_lock_pc", "winctrl_monitor_off", "winctrl_shutdown_pc", "winctrl_notify"])
    ]
};

definitions.push({
    type: "winctrl_param",
    message0: "Parameter %1 Standard %2",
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
    Blockly.defineBlocksWithJsonArray(definitions);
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
function addBlocks(category, types) {
    const c=toolbox.contents.find(c=>c.name===category);
    for(const type of types) c.contents.push({kind:"block",type});
}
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
addBlocks("Maus",["winctrl_double_click","winctrl_mouse_click_at"]);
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
addBlocks("Programme",["winctrl_close_window","winctrl_minimize_window","winctrl_maximize_window","winctrl_wait_window","winctrl_if_process","winctrl_move_window","winctrl_resize_window","winctrl_window_bounds"]);
addBlocks("Abfragen",["winctrl_process_running"]);
addBlocks("Medien",["winctrl_volume","winctrl_mute","winctrl_media_next","winctrl_media_previous"]);
addBlocks("Schleifen",["winctrl_loop","controls_flow_statements","winctrl_try_catch","winctrl_retry","winctrl_error_message"]);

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
        tooltip: "Wie der Block ohne „(Wert)“, nimmt aber einen Wertblock an, z. B. Variable, Parameter, Text oder Abfrage."
    });
}
valueAction("focus_window", "Fenster fokussieren (Wert)", 160, ["VALUE"]);
valueAction("close_window", "Fenster schließen (Wert)", 160, ["VALUE"]);
valueAction("minimize_window", "Fenster minimieren (Wert)", 160, ["VALUE"]);
valueAction("maximize_window", "Fenster maximieren (Wert)", 160, ["VALUE"]);
valueAction("wait_window", "Warten bis Fenster existiert (Wert)", 290, ["VALUE"]);
valueAction("move_window", "Fenster verschieben (Wert) nach X,Y", 160, ["VALUE", "POS"]);
valueAction("resize_window", "Fenster Größe ändern (Wert) auf Breite,Höhe", 160, ["VALUE", "SIZE"]);
valueAction("start_app", "Programm starten (Wert)", 160, ["VALUE"]);
valueAction("start_app_hidden", "Programm unsichtbar starten (Wert)", 160, ["VALUE"]);
valueAction("start_store_app", "Store-App starten (Wert)", 160, ["VALUE"]);
valueAction("open_url", "Webseite öffnen (Wert)", 160, ["VALUE"]);
valueAction("type_text", "Text tippen (Wert)", 20, ["VALUE"]);
valueAction("set_clipboard", "Text in Zwischenablage kopieren (Wert)", 20, ["VALUE"]);
valueAction("press_key", "Taste drücken (Wert)", 20, ["VALUE"]);
valueAction("hotkey", "Tastenkombination (Wert)", 20, ["VALUE"]);
valueAction("mouse_move", "Maus bewegen zu X,Y (Wert)", 260, ["VALUE"]);
valueAction("mouse_drag", "Mit linker Taste ziehen zu X,Y (Wert)", 260, ["VALUE"]);
valueAction("scroll", "Scrollen (Wert)", 260, ["VALUE"]);
valueAction("wait", "Warte Sekunden (Wert)", 290, ["VALUE"]);
valueAction("volume", "Lautstärke setzen in % (Wert)", 120, ["VALUE"]);

definitions.push({type:"winctrl_window_exists_value",message0:"Fenster vorhanden (Wert) %1",args0:[{type:"input_value",name:"VALUE"}],output:"Boolean",colour:210});
definitions.push({type:"winctrl_process_running_value",message0:"Prozess läuft (Wert) %1",args0:[{type:"input_value",name:"VALUE"}],output:"Boolean",colour:210});
definitions.push({type:"winctrl_window_bounds_value",message0:"Fensterposition und -größe (X,Y,B,H) (Wert) %1",args0:[{type:"input_value",name:"VALUE"}],output:"String",colour:160,tooltip:"Liefert X,Y,Breite,Höhe des Fensters als Text, z.B. für eine Variable."});
definitions.push({type:"winctrl_file_exists_value",message0:"Datei vorhanden (Wert) %1",args0:[{type:"input_value",name:"VALUE"}],output:"Boolean",colour:210});
definitions.push({type:"winctrl_if_process_value",message0:"Wenn Prozess läuft (Wert) %1",args0:[{type:"input_value",name:"VALUE"}],message1:"dann %1",args1:[{type:"input_statement",name:"DO"}],message2:"sonst %1",args2:[{type:"input_statement",name:"ELSE"}],previousStatement:null,nextStatement:null,colour:210});
definitions.push({
    type: "winctrl_mouse_click_at_value",
    message0: "Maus bewegen zu X,Y (Wert) %1 und klicken %2",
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
    message0: "Benachrichtigung (Wert) Typ %1 Titel %2 Text %3 Dauer %4 s Größe %5 Position %6 Stil %7 Balken %8 Text zentrieren %9 Vollbild %10",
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
    message0: "Screenshot speichern unter (Wert) %1 Bildschirm %2 Bereich %3",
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
    message0: "Text lesen (Wert) Bereich %1 Bildschirm %2 Sprache %3",
    args0: ocrValueArgs(),
    output: "String",
    colour: 190,
    tooltip: OCR_TOOLTIP
});
definitions.push({
    type: "winctrl_wait_text_value",
    message0: "Warten bis Text erscheint (Wert) %1 Bereich %2 Bildschirm %3 Sprache %4 maximal %5 Sekunden",
    args0: [{type: "input_value", name: "VALUE"}, ...ocrArgs(), {type: "field_number", name: "SECONDS", value: 10, min: 0, max: 7200}],
    previousStatement: null,
    nextStatement: null,
    colour: 190,
    tooltip: OCR_TOOLTIP
});
definitions.push({
    type: "winctrl_click_text_value",
    message0: "Auf Text klicken (Wert) %1 Bereich %2 Bildschirm %3 Sprache %4 Maustaste %5",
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
    message0: "Bild gefunden (Wert) %1 Bildschirm %2 Konfidenz %3",
    args0: imageValueArgs(),
    output: "Boolean",
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_image_position_value",
    message0: "Position von Bild (X,Y) (Wert) %1 Bildschirm %2 Konfidenz %3",
    args0: imageValueArgs(),
    output: "String",
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_wait_image_value",
    message0: "Warten bis Bild erscheint (Wert) %1 Bildschirm %2 Konfidenz %3 maximal %4 Sekunden",
    args0: [...imageValueArgs(), {type: "field_number", name: "SECONDS", value: 10, min: 0, max: 7200}],
    previousStatement: null,
    nextStatement: null,
    colour: 200,
    tooltip: IMAGE_TOOLTIP
});
definitions.push({
    type: "winctrl_click_image_value",
    message0: "Auf Bild klicken (Wert) %1 Bildschirm %2 Konfidenz %3 Maustaste %4",
    args0: [...imageValueArgs(), {type: "field_dropdown", name: "BUTTON", options: [["Links", "left"], ["Rechts", "right"], ["Doppelklick", "double"], ["Mitte", "middle"]]}],
    previousStatement: null,
    nextStatement: null,
    colour: 260,
    tooltip: IMAGE_TOOLTIP
});

addBlocks("Programme", ["winctrl_focus_window_value", "winctrl_close_window_value", "winctrl_minimize_window_value",
    "winctrl_maximize_window_value", "winctrl_wait_window_value", "winctrl_move_window_value", "winctrl_resize_window_value",
    "winctrl_window_bounds_value", "winctrl_if_process_value", "winctrl_start_app_value", "winctrl_start_app_hidden_value",
    "winctrl_start_store_app_value", "winctrl_open_url_value"]);
addBlocks("Abfragen", ["winctrl_window_exists_value", "winctrl_process_running_value", "winctrl_file_exists_value"]);
addBlocks("OCR", ["winctrl_read_text_value", "winctrl_wait_text_value", "winctrl_click_text_value"]);
addBlocks("Eingabe", ["winctrl_type_text_value", "winctrl_set_clipboard_value", "winctrl_press_key_value", "winctrl_hotkey_value"]);
addBlocks("Maus", ["winctrl_mouse_move_value", "winctrl_mouse_drag_value", "winctrl_mouse_click_at_value", "winctrl_scroll_value"]);
addBlocks("Bildschirm", ["winctrl_screenshot_value"]);
addBlocks("Bilderkennung", ["winctrl_image_exists_value", "winctrl_image_position_value", "winctrl_wait_image_value", "winctrl_click_image_value"]);
addBlocks("Medien", ["winctrl_volume_value"]);
addBlocks("System", ["winctrl_wait_value", "winctrl_notify_value"]);

// Editor wizards: read mouse coordinates and window titles for the selected block.
const wizardPointBlocks = new Set(["winctrl_mouse_move", "winctrl_mouse_drag", "winctrl_mouse_click_at"]);
const wizardWindowBlocks = new Set([
    "winctrl_focus_window", "winctrl_close_window", "winctrl_minimize_window",
    "winctrl_maximize_window", "winctrl_wait_window", "winctrl_window_exists",
    "winctrl_move_window", "winctrl_resize_window", "winctrl_window_bounds"
]);
const wizardImageBlocks = new Set([
    "winctrl_image_exists", "winctrl_image_position", "winctrl_wait_image", "winctrl_click_image"
]);
const wizardAreaBlocks = new Set(["winctrl_read_text", "winctrl_wait_text", "winctrl_click_text", "winctrl_screenshot"]);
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
    if (!field) return notify("Dieser Block hat kein passendes Feld.", {kind: "error"});
    field.setValue(String(value));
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
