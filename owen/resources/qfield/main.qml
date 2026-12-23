// Owen en QField: el mismo chat, el mapa y los layouts del QGIS del escritorio, por la red local.
// QGIS entrega este archivo con los datos del enlace adentro (ver owen/core/qfield_link.py).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "cripto.js" as Cripto

Item {
    id: owen
    readonly property var link: ({}) /* ENLACE */
    property var store: null
    property var keys: null             // de la conexión en uso
    property string kid: ""
    property string sid: ""
    property int seq: 0
    property int hostIndex: 0
    property var hosts: link.hosts || []
    property string phase: "off"        // off · pairing · waiting · online · lost · denied
    property string number: ""
    property string notice: ""
    property int rev: 0
    property string epoch: ""
    property var status: ({})
    property int generation: 0          // invalida las respuestas de conexiones viejas
    property int tries: 0
    property bool syncing: false
    property bool sending: false
    readonly property bool online: phase === "online"
    readonly property bool busy: !!status.busy
    readonly property var mainWindow: iface.mainWindow()

    readonly property var c: dark ? ({base: "#181a19", side: "#1d201f", card: "#222524", raised: "#2c302e", line: "#303533",
        accent: "#10b981", soft: "#1b3129", onAccent: "#052e16", ink: "#f3f4f6", dim: "#9ca3af", bad: "#f87171"}) :
        ({base: "#f7f8f7", side: "#eff2f0", card: "#ffffff", raised: "#ecefed", line: "#dfe4e1",
        accent: "#059669", soft: "#dff5ec", onAccent: "#ffffff", ink: "#1f2937", dim: "#5b6470", bad: "#c62828"})
    property bool dark: true

    // Medidas del teléfono. Si QField no dice cuánto ocupa la barra de estado y la ventana llega hasta arriba, se deja su alto usual.
    property bool touch: Qt.platform.os === "android" || Qt.platform.os === "ios"
    readonly property real topGap: mainWindow.sceneTopMargin || (touch && mainWindow.height >= Screen.height - 1 ? 32 : 0)
    readonly property real bottomGap: mainWindow.sceneBottomMargin || 0
    property bool keysShown: Qt.inputMethod.visible
    property real keysHeight: Qt.inputMethod.keyboardRectangle.height
    property real keysUsual: 0          // lo que midió el teclado la última vez, como parte del alto de la pantalla

    // ------------------------------------------------------------------ idioma
    readonly property var words: ({
        "Ver mi QGIS": ["See my QGIS", "Ver meu QGIS", "Voir mon QGIS"],
        "Mapa": ["Map", "Mapa", "Carte"],
        "Escribe a Owen…": ["Write to Owen…", "Escreva para o Owen…", "Écris à Owen…"],
        "Aceptar": ["Accept", "Aceitar", "Accepter"],
        "Cancelar": ["Cancel", "Cancelar", "Annuler"],
        "Este plan sólo se puede aceptar frente a QGIS.": ["This plan can only be accepted at the computer.",
            "Este plano só pode ser aceito no computador.", "Ce plan ne peut être accepté que sur l’ordinateur."],
        "Plan propuesto": ["Proposed plan", "Plano proposto", "Plan proposé"],
        "Plan aprobado": ["Plan approved", "Plano aprovado", "Plan approuvé"],
        "Plan cancelado": ["Plan cancelled", "Plano cancelado", "Plan annulé"],
        "Tocar para ver la imagen": ["Tap to see the image", "Toque para ver a imagem", "Touche pour voir l’image"],
        "En QGIS pulsa «Autorizar» si ves este mismo número": ["In QGIS press “Authorize” if you see this same number",
            "No QGIS clique em «Autorizar» se vir este mesmo número", "Dans QGIS, clique sur « Autoriser » si tu vois ce même numéro"],
        "Conectando con %1…": ["Connecting to %1…", "Conectando com %1…", "Connexion à %1…"],
        "Sin conexión con QGIS. Revisa que la computadora esté encendida, con QGIS abierto, y en la misma red que este teléfono.": [
            "No connection to QGIS. Check that the computer is on, with QGIS open, and on the same network as this phone.",
            "Sem conexão com o QGIS. Verifique se o computador está ligado, com o QGIS aberto e na mesma rede deste telefone.",
            "Pas de connexion à QGIS. Vérifie que l’ordinateur est allumé, avec QGIS ouvert, et sur le même réseau que ce téléphone."],
        "Este enlace ya no vale. En QGIS abre «Conectar QField» y escanea el código nuevo.": [
            "This link is no longer valid. In QGIS open “Connect QField” and scan the new code.",
            "Este link não vale mais. No QGIS abra «Conectar QField» e leia o novo código.",
            "Ce lien n’est plus valable. Dans QGIS, ouvre « Connecter QField » et scanne le nouveau code."],
        "Reintentar": ["Retry", "Tentar de novo", "Réessayer"],
        "No llegó a QGIS. Intenta de nuevo.": ["It did not reach QGIS. Try again.", "Não chegou ao QGIS. Tente de novo.",
            "Ce n’est pas arrivé à QGIS. Réessaie."],
        "Seguir a QGIS": ["Follow QGIS", "Seguir o QGIS", "Suivre QGIS"],
        "Mi posición": ["My position", "Minha posição", "Ma position"],
        "Activa el posicionamiento de QField y espera una ubicación.": ["Turn on positioning in QField and wait for a location.",
            "Ative o posicionamento do QField e aguarde uma localização.", "Active le positionnement de QField et attends une position."],
        "El proyecto no tiene layouts.": ["The project has no layouts.", "O projeto não tem layouts.", "Le projet n’a pas de mises en page."],
        "Pídele lo mismo que en QGIS. Los cambios esperan tu «Aceptar».": ["Ask the same as in QGIS. Changes wait for your “Accept”.",
            "Peça o mesmo que no QGIS. As mudanças esperam seu «Aceitar».", "Demande la même chose que dans QGIS. Les changements attendent ton « Accepter »."],
        "¿Qué capas hay en el proyecto?": ["What layers are in the project?", "Que camadas há no projeto?", "Quelles couches y a-t-il dans le projet ?"],
        "Deshaz el último cambio": ["Undo the last change", "Desfaça a última mudança", "Annule le dernier changement"],
        "Cerrar esa ventana": ["Close that window", "Fechar essa janela", "Fermer cette fenêtre"],
        "Página %1 de %2": ["Page %1 of %2", "Página %1 de %2", "Page %1 sur %2"],
        "QGIS espera respuesta en una ventana: %1": ["QGIS is waiting in a window: %1", "O QGIS espera resposta numa janela: %1",
            "QGIS attend une réponse dans une fenêtre : %1"],
        "Owen ya contestó": ["Owen has answered", "O Owen já respondeu", "Owen a répondu"]
    })

    function tr(text) {
        const i = ["en", "pt", "fr"].indexOf(link.lang)
        return i < 0 || !words[text] ? text : words[text][i]
    }

    // ------------------------------------------------------------------ enlace
    function begin() {
        generation++
        syncing = false
        sid = ""
        if (!link.kid) {
            phase = "denied"
            return
        }
        const saved = store && store.data ? JSON.parse(store.data) : null
        if (saved && saved.link === link.kid && saved.key) {
            keys = Cripto.keys(Cripto.unhex(saved.key))
            kid = saved.kid
            number = saved.number || ""
            if (saved.hosts)
                hosts = saved.hosts.concat((link.hosts || []).filter(h => saved.hosts.indexOf(h) < 0))
            hello()
        } else {
            pair()
        }
    }

    function remember(values) {
        if (!store)
            return
        const saved = store.data ? JSON.parse(store.data) : {}
        for (const k in values)
            saved[k] = values[k]
        store.data = JSON.stringify(saved)
    }

    function post(k, id, value, limit, done) {
        const mine = generation, sealed = Cripto.seal(k, id, value)
        const xhr = new XMLHttpRequest()
        const guard = timerMaker.createObject(owen, {interval: limit})
        let over = false
        const finish = function (answer, problem) {
            if (over)
                return
            over = true
            guard.stop()
            guard.destroy()
            if (mine === generation)
                done(answer, problem)
        }
        guard.triggered.connect(function () { finish(null, "network"); xhr.abort() })
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            let body = null
            try {
                body = JSON.parse(xhr.responseText)
            } catch (e) { }
            if (xhr.status === 403 && body && body.e) {
                finish(null, "denied")
            } else if (xhr.status === 200 && body) {
                try {
                    finish(Cripto.unseal(k, id, sealed.nonce, body), "")
                } catch (e) {
                    finish(null, "network")
                }
            } else {
                finish(null, "network")
            }
        }
        guard.start()
        xhr.open("POST", "http://" + hosts[hostIndex % hosts.length] + ":" + link.port + "/o")
        xhr.setRequestHeader("Content-Type", "application/json")
        xhr.send(JSON.stringify(sealed.box))
    }

    function lost(again) {
        hostIndex = (hostIndex + 1) % hosts.length
        tries++
        syncing = false
        if (tries >= hosts.length)
            phase = "lost"
        later.action = again
        later.interval = tries < hosts.length ? 50 : Math.min(15000, 1000 * tries)
        later.restart()
    }

    function pair() {
        phase = "pairing"
        const k = Cripto.keys(Cripto.unhex(link.secret))
        const mine = Cripto.random(32), pub = Cripto.x25519(mine, Cripto.base())
        const ask = function () {
            post(k, link.kid, {op: "pair", pub: Cripto.hex(pub), name: Qt.platform.os === "ios" ? "iPhone" :
                 Qt.platform.os === "android" ? "Android" : "QField"}, 5000, function (a, problem) {
                if (problem === "denied" || a && !a.pub) {
                    phase = "denied"
                } else if (problem) {
                    lost(ask)
                } else {
                    tries = 0
                    const s = Cripto.agree(Cripto.unhex(link.secret), mine, pub, Cripto.unhex(a.pub))
                    keys = Cripto.keys(s.key)
                    kid = s.kid
                    number = s.number
                    phase = "waiting"
                    pending.hex = Cripto.hex(s.key)
                    approval()
                }
            })
        }
        ask()
    }

    QtObject { id: pending; property string hex: "" }

    function approval() {
        post(keys, kid, {op: "hello"}, 5000, function (a, problem) {
            if (problem === "denied") {         // rechazado, o el código caducó
                phase = "denied"
            } else if (a && a.sid) {
                remember({link: link.kid, key: pending.hex, kid: kid, number: number, hosts: a.hosts})
                welcome(a)
            } else {
                if (problem)
                    hostIndex = (hostIndex + 1) % hosts.length
                later.action = approval
                later.interval = 1500
                later.restart()
            }
        })
    }

    function hello() {
        if (phase !== "lost")
            phase = "pairing"
        number = ""
        post(keys, kid, {op: "hello"}, 5000, function (a, problem) {
            if (problem === "denied") {
                phase = "denied"
            } else if (problem || !a.sid) {
                lost(hello)
            } else {
                welcome(a)
            }
        })
    }

    function welcome(a) {
        // La dirección que contestó va primero la próxima vez.
        const good = hosts[hostIndex % hosts.length]
        const fresh = [good].concat((a.hosts || []).concat(hosts).filter((h, i, all) => h !== good && all.indexOf(h) === i))
        hosts = fresh.slice(0, 8)
        hostIndex = 0
        remember({hosts: hosts})
        tries = 0
        sid = a.sid
        seq = 0
        epoch = ""
        rev = 0
        phase = "online"
        sync(false)
    }

    function call(op, args, limit, done) {
        const body = Object.assign({}, args, {op: op, sid: sid, q: ++seq})
        post(keys, kid, body, limit, function (a, problem) {
            if (problem === "denied") {
                phase = "denied"
            } else if (a && a.e === "session") {
                generation++
                syncing = false
                hello()
                done(null, "network")
            } else {
                done(a, problem || (a && a.e) || "")
            }
        })
    }

    function wanted() {
        return panel.visible || busy || !!status.pending
    }

    function sync(wait) {
        if (syncing || !online)
            return
        if (!wanted()) {                 // con el panel cerrado no se gasta batería
            return
        }
        syncing = true
        call("sync", {since: rev, epoch: epoch, wait: wait}, wait ? 28000 : 8000, function (a, problem) {
            syncing = false
            if (problem) {
                if (online)
                    lost(hello)
                return
            }
            absorb(a)
            soon.restart()
        })
    }

    function absorb(a) {
        if (a.fresh)
            entries.clear()
        epoch = a.epoch
        rev = a.rev
        let answered = false
        for (const e of a.items) {
            const row = {eid: e.id, kind: e.kind, body: e.text || "", done: e.done || "", ok: e.ok !== false,
                         extra: JSON.stringify(e), shot: ""}
            let at = -1
            for (let i = entries.count - 1; i >= 0 && at < 0; i--)
                if (entries.get(i).eid === e.id)
                    at = i
            if (at < 0)
                entries.append(row)
            else
                entries.set(at, {body: row.body, done: row.done, extra: row.extra})
            answered = answered || !a.fresh && (e.kind === "owen" || e.kind === "plan" && !e.done)
        }
        if (a.state)
            status = a.state
        if (answered && !panel.visible)
            toast(tr("Owen ya contestó"))
        if (a.items.length)
            Qt.callLater(chat.positionViewAtEnd)
    }

    function act(op, args, done) {
        notice = ""
        sending = true
        call(op, args || {}, 45000, function (a, problem) {
            sending = false
            if (problem)
                notice = a && a.text ? a.text : tr("No llegó a QGIS. Intenta de nuevo.")
            else if (a.text)
                notice = a.text
            if (done)
                done(a, problem)
            sync(false)
        })
    }

    function toast(text) {
        try {
            mainWindow.displayToast(text)
        } catch (e) { }
    }

    function place() {
        try {
            const source = iface.positioning(), p = source && source.active ? source.positionInformation : null
            if (p && p.latitudeValid && p.longitudeValid && Math.abs(p.latitude) <= 90 && Math.abs(p.longitude) <= 180)
                return {lat: p.latitude, lon: p.longitude, acc: p.haccValid ? p.hacc : null}
        } catch (e) { }
        notice = tr("Activa el posicionamiento de QField y espera una ubicación.")
        return null
    }

    function say(text) {
        text = text.trim()
        if (text)
            act("say", {text: text.slice(0, 4000)}, function (a, problem) {
                if (!problem)
                    input.clear()
            })
    }

    Component { id: timerMaker; Timer { } }
    Timer { id: later; property var action: null; onTriggered: if (action) action() }
    Timer { id: soon; interval: 60; onTriggered: owen.sync(true) }
    ListModel { id: entries }

    Component.onCompleted: {
        for (const from of ["import QtCore", "import Qt.labs.settings"]) {
            try {
                store = Qt.createQmlObject(from + "; Settings { category: 'OwenQField'; property string data: '' }", owen)
                break
            } catch (e) { }
        }
        iface.addItemToPluginsToolbar(openButton)
        const saved = store && store.data ? JSON.parse(store.data) : null
        if (link.kid && (!saved || saved.link !== link.kid))        // recién instalado: pedir permiso ya
            panel.open()
    }
    Component.onDestruction: generation++

    Connections {
        target: Qt.application
        function onStateChanged() {
            if (Qt.application.state === Qt.ApplicationActive && panel.visible && owen.phase === "lost") {
                owen.tries = 0
                later.interval = 50
                later.restart()
            }
        }
    }

    // ------------------------------------------------------------------ piezas
    component Flat: AbstractButton {
        id: flat
        property color tint: owen.c.card
        property color ink: owen.c.ink
        property color edge: owen.c.line
        property bool strong: false
        implicitHeight: 44
        implicitWidth: caption.implicitWidth + 28
        opacity: enabled ? 1 : 0.45
        Accessible.name: text
        background: Rectangle {
            radius: 10
            color: flat.strong ? owen.c.accent : flat.checked ? owen.c.soft : flat.tint
            border.width: flat.strong ? 0 : 1
            border.color: flat.checked ? owen.c.accent : flat.edge
            opacity: flat.down ? 0.7 : 1
        }
        contentItem: Text {
            id: caption
            text: flat.text
            color: flat.strong ? owen.c.onAccent : flat.checked ? owen.c.accent : flat.ink
            font.pixelSize: 15
            font.bold: flat.strong
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }

    // Imagen que se arrastra y se amplía con dos dedos. Si `live`, al soltar avisa qué rectángulo quedó a la vista.
    component Viewer: Item {
        id: viewer
        property alias source: picture.source
        property bool live: false
        property bool loading: false
        signal settled(real x, real y, real w, real h)      // fracciones de la imagen actual
        clip: true
        function reset() {
            stage.scale = 1
            stage.x = 0
            stage.y = 0
        }
        function zoom(factor) {
            stage.scale = Math.max(live ? 0.1 : 1, Math.min(20, stage.scale * factor))
            if (stage.scale === 1 && !live)
                reset()
            quiet.restart()
        }
        Item {
            id: stage
            width: viewer.width
            height: viewer.height
            Image {
                id: picture
                anchors.fill: parent
                fillMode: Image.PreserveAspectFit
                cache: false
                asynchronous: false
            }
        }
        PinchHandler {
            target: stage
            rotationAxis.enabled: false
            minimumScale: viewer.live ? 0.1 : 1
            maximumScale: 20
            onActiveChanged: if (!active) quiet.restart()
        }
        DragHandler {
            target: stage
            onActiveChanged: if (!active) quiet.restart()
        }
        TapHandler { onDoubleTapped: viewer.live ? viewer.zoom(2) : viewer.reset() }
        Timer {
            id: quiet
            interval: 350
            onTriggered: {
                if (!viewer.live || (stage.scale === 1 && !stage.x && !stage.y))
                    return
                const s = stage.scale, left = stage.x + viewer.width * (1 - s) / 2, top = stage.y + viewer.height * (1 - s) / 2
                viewer.settled(-left / s / viewer.width, -top / s / viewer.height, 1 / s, 1 / s)
            }
        }
        BusyIndicator {
            anchors.centerIn: parent
            running: viewer.loading
            visible: running
        }
    }

    AbstractButton {
        id: openButton
        objectName: "owenButton"
        implicitWidth: 48
        implicitHeight: 48
        Accessible.name: "Owen"
        background: Rectangle { color: openButton.down ? "#04523f" : "#10b981"; radius: 24 }
        contentItem: Image { source: "owen.svg"; sourceSize: Qt.size(64, 64); fillMode: Image.PreserveAspectFit }
        onClicked: panel.open()
    }

    // En la pantalla de inicio de QField no se ve su barra de complementos: ahí Owen pone su propio botón.
    AbstractButton {
        id: homeButton
        objectName: "owenHome"
        parent: owen.mainWindow.contentItem
        z: 1000
        visible: owen.away
        anchors { right: parent ? parent.right : undefined; bottom: parent ? parent.bottom : undefined
                  rightMargin: 16; bottomMargin: 20 + owen.bottomGap }
        implicitHeight: 56
        leftPadding: 10
        rightPadding: 18
        Accessible.name: text
        text: owen.tr("Ver mi QGIS")
        background: Rectangle { color: homeButton.down ? "#04523f" : "#10b981"; radius: 28 }
        contentItem: Row {
            spacing: 8
            Image { source: "owen.svg"; sourceSize: Qt.size(72, 72); width: 36; height: 36; anchors.verticalCenter: parent.verticalCenter }
            Text { text: homeButton.text; color: "#052e16"; font { pixelSize: 16; bold: true }
                   anchors.verticalCenter: parent.verticalCenter }
        }
        onClicked: panel.open()
    }

    property bool away: false

    // ¿El botón de la barra queda tapado por otra pantalla de QField?
    function covered() {
        const top = mainWindow.contentItem
        try {
            const home = iface.findItemByObjectName("welcomeScreen")
            if (home)
                return home.visible
        } catch (e) { }
        if (!openButton.visible || !openButton.width)
            return true
        // Baja desde la ventana por lo que está encima en ese punto; si se sale del camino del botón, algo lo tapa.
        const path = []
        for (let i = openButton; i && i !== top; i = i.parent)
            path.push(i)
        for (let at = top; at !== openButton;) {
            const p = openButton.mapToItem(at, openButton.width / 2, openButton.height / 2)
            at = at.childAt(p.x, p.y)
            if (path.indexOf(at) < 0)
                return true
        }
        return false
    }

    Timer {
        interval: 700
        repeat: true
        running: Qt.application.state === Qt.ApplicationActive
        triggeredOnStart: true
        onTriggered: owen.away = owen.covered()
    }

    // ------------------------------------------------------------------ panel
    Popup {
        id: panel
        objectName: "owenPanel"
        parent: owen.mainWindow.contentItem
        width: parent ? parent.width : 0
        height: parent ? parent.height : 0
        padding: 0
        modal: true
        closePolicy: Popup.CloseOnEscape
        background: Rectangle { color: owen.c.base }
        property real tallest: 0
        function turned() {             // al girar el teléfono se mide de nuevo
            tallest = height
            owen.keysUsual = 0
            learn()
        }
        function learn() {
            if (owen.keysShown && owen.keysHeight > 80 && keyboard > 80)
                owen.keysUsual = keyboard / height
        }
        onHeightChanged: tallest = Math.max(tallest, height)
        onWidthChanged: Qt.callLater(turned)
        // Android recorre toda la ventana hacia arriba si el teclado va a tapar el cuadro, y se lleva el encabezado.
        // Por eso el cuadro sube primero, con el hueco que el teclado suele ocupar, y después se pide el teclado.
        property bool reserved: false
        readonly property real keyboard: {
            if (tallest - height > 100)         // el sistema ya encogió la ventana
                return 0
            const usual = reserved ? height * (owen.keysUsual || 0.5) : 0
            if (!owen.keysShown)
                return usual
            const h = owen.keysHeight > height * 0.75 ? owen.keysHeight / Screen.devicePixelRatio : owen.keysHeight
            return h > 80 ? h : usual
        }
        readonly property bool typing: keyboard > 0
        function type() {
            reserved = true
            calling.restart()
            giveUp.restart()
        }
        Connections {
            target: owen
            function onKeysShownChanged() {
                if (!owen.keysShown)
                    panel.reserved = false
            }
        }
        onKeyboardChanged: {
            Qt.callLater(learn)
            if (typing)
                Qt.callLater(chat.positionViewAtEnd)
        }
        Timer {         // ya con el cuadro en su lugar nuevo
            id: calling
            interval: 60
            onTriggered: {
                input.forceActiveFocus()
                Qt.inputMethod.show()
            }
        }
        Timer { id: giveUp; interval: 1500; onTriggered: if (!owen.keysShown) panel.reserved = false }    // teclado físico
        onClosed: reserved = false
        onOpened: {
            if (owen.phase === "off" || owen.phase === "lost" || owen.phase === "denied") {
                owen.tries = 0
                owen.begin()
            } else {
                owen.sync(false)
            }
        }

        contentItem: ColumnLayout {
            spacing: 0

            Rectangle {     // sin encabezado, la hora y los iconos del teléfono siguen libres
                Layout.fillWidth: true
                Layout.preferredHeight: owen.topGap
                visible: !head.visible
                color: owen.c.side
            }

            Rectangle {
                id: head
                Layout.fillWidth: true
                objectName: "owenHead"
                visible: !panel.typing || panel.height - panel.keyboard > 260      // teléfono acostado: primero el cuadro
                Layout.preferredHeight: 56 + owen.topGap
                color: owen.c.side
                RowLayout {
                    anchors { fill: parent; topMargin: owen.topGap; leftMargin: 12; rightMargin: 6 }
                    spacing: 10
                    Image { source: "owen.svg"; sourceSize: Qt.size(72, 72); Layout.preferredWidth: 34; Layout.preferredHeight: 34 }
                    ColumnLayout {
                        spacing: 0
                        Layout.fillWidth: true
                        Text {
                            text: owen.status.project || "Owen"
                            color: owen.c.ink
                            font { pixelSize: 16; bold: true }
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        RowLayout {
                            spacing: 6
                            Rectangle {
                                implicitWidth: 8; implicitHeight: 8; radius: 4
                                color: owen.online ? owen.c.accent : owen.c.bad
                            }
                            Text { text: "QGIS · " + (owen.link.pc || ""); color: owen.c.dim; font.pixelSize: 12
                                   elide: Text.ElideRight; Layout.fillWidth: true }
                        }
                    }
                    Flat { text: "✕"; tint: "transparent"; edge: "transparent"; onClicked: panel.close()
                           objectName: "owenClose" }
                }
            }

            TabBar {
                id: tabs
                objectName: "owenTabs"
                Layout.fillWidth: true
                visible: owen.online && (!panel.typing || panel.height - panel.keyboard > 260)
                spacing: 0
                background: Rectangle { color: owen.c.side }
                contentItem: ListView {         // sin la raya rosa del estilo de QField
                    model: tabs.contentModel
                    currentIndex: tabs.currentIndex
                    orientation: ListView.Horizontal
                    interactive: false
                }
                Repeater {
                    model: ["Chat", owen.tr("Mapa"), "Layouts"]
                    TabButton {
                        id: tab
                        required property string modelData
                        implicitHeight: 42
                        text: modelData
                        background: Rectangle {
                            color: "transparent"
                            Rectangle { width: parent.width; height: 2; anchors.bottom: parent.bottom
                                        color: tab.checked ? owen.c.accent : owen.c.line }
                        }
                        contentItem: Text {
                            text: tab.text
                            color: tab.checked ? owen.c.accent : owen.c.dim
                            font { pixelSize: 14; bold: tab.checked }
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                }
                onCurrentIndexChanged: {
                    Qt.inputMethod.hide()
                    if (currentIndex === 1)
                        Qt.callLater(mapPage.load)
                    else if (currentIndex === 2)
                        layoutPage.load()
                }
            }

            // ---- sin conexión todavía
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !owen.online
                ColumnLayout {
                    anchors.centerIn: parent
                    width: parent.width - 48
                    spacing: 18
                    BusyIndicator {
                        Layout.alignment: Qt.AlignHCenter
                        running: owen.phase === "pairing" || owen.phase === "waiting"
                        visible: running
                    }
                    Text {
                        objectName: "owenNumber"
                        visible: owen.phase === "waiting"
                        text: owen.number
                        color: owen.c.accent
                        font { pixelSize: 44; bold: true; letterSpacing: 3 }
                        Layout.alignment: Qt.AlignHCenter
                    }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        horizontalAlignment: Text.AlignHCenter
                        color: owen.c.ink
                        font.pixelSize: 16
                        text: owen.phase === "waiting" ? owen.tr("En QGIS pulsa «Autorizar» si ves este mismo número") :
                              owen.phase === "denied" ? owen.tr("Este enlace ya no vale. En QGIS abre «Conectar QField» y escanea el código nuevo.") :
                              owen.phase === "lost" ? owen.tr("Sin conexión con QGIS. Revisa que la computadora esté encendida, con QGIS abierto, y en la misma red que este teléfono.") :
                              owen.tr("Conectando con %1…").arg(owen.link.pc || "QGIS")
                    }
                    Flat {
                        visible: owen.phase === "lost" || owen.phase === "denied"
                        strong: true
                        text: owen.tr("Reintentar")
                        Layout.alignment: Qt.AlignHCenter
                        onClicked: { later.stop(); owen.tries = 0; owen.phase = "pairing"; owen.begin() }
                    }
                }
            }

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: owen.online
                currentIndex: tabs.currentIndex

                // ---- chat
                ColumnLayout {
                    spacing: 0
                    ListView {
                        id: chat
                        objectName: "owenChat"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 10
                        topMargin: 12
                        bottomMargin: 12
                        model: entries
                        cacheBuffer: 2000
                        ScrollBar.vertical: ScrollBar { }
                        delegate: Loader {
                            id: row
                            required property int index
                            required property int eid
                            required property string kind
                            required property string body
                            required property string done
                            required property bool ok
                            required property string extra
                            required property string shot
                            readonly property var data_: JSON.parse(extra)
                            width: chat.width
                            sourceComponent: kind === "user" ? mine : kind === "plan" ? plan : kind === "options" ? choices :
                                             kind === "image" ? image : kind === "step" ? step : words_
                            Component {
                                id: mine
                                Item {
                                    implicitHeight: bubble.height
                                    Rectangle {
                                        id: bubble
                                        anchors.right: parent.right
                                        anchors.rightMargin: 12
                                        width: Math.min(row.width * 0.84, said.implicitWidth + 24)
                                        height: said.height + 18
                                        radius: 12
                                        color: owen.c.raised
                                        Text {
                                            id: said
                                            x: 12; y: 9
                                            width: Math.min(implicitWidth, row.width * 0.84 - 24)
                                            text: row.body
                                            textFormat: Text.PlainText
                                            color: owen.c.ink
                                            font.pixelSize: 15
                                            wrapMode: Text.Wrap
                                        }
                                    }
                                }
                            }
                            Component {
                                id: words_
                                Item {
                                    implicitHeight: written.height + (row.kind === "lesson" ? 16 : 0)
                                    Rectangle {
                                        visible: row.kind === "lesson"
                                        anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                                        radius: 10
                                        color: owen.c.card
                                        border.color: owen.c.line
                                    }
                                    Text {
                                        id: written
                                        x: row.kind === "lesson" ? 24 : 14
                                        y: row.kind === "lesson" ? 8 : 0
                                        width: parent.width - 2 * x
                                        text: row.body
                                        textFormat: row.kind === "owen" || row.kind === "lesson" ? Text.MarkdownText : Text.PlainText
                                        color: row.kind === "error" ? owen.c.bad : row.kind === "note" ? owen.c.dim : owen.c.ink
                                        linkColor: owen.c.accent
                                        font.pixelSize: row.kind === "note" ? 13 : 15
                                        wrapMode: Text.Wrap
                                        onLinkActivated: url => { if (/^https?:/.test(url)) Qt.openUrlExternally(url) }
                                    }
                                }
                            }
                            Component {
                                id: step
                                Item {
                                    implicitHeight: title.height + (detail.visible ? detail.height + 2 : 0)
                                    property bool open: !row.ok
                                    Text {
                                        id: title
                                        x: 14
                                        width: parent.width - 28
                                        text: (row.ok ? "✓ " : "✕ ") + (row.data_.title || "")
                                        color: row.ok ? owen.c.dim : owen.c.bad
                                        font.pixelSize: 14
                                        wrapMode: Text.Wrap
                                    }
                                    Text {
                                        id: detail
                                        visible: parent.open && row.body
                                        anchors { top: title.bottom; topMargin: 2 }
                                        x: 30
                                        width: parent.width - 44
                                        text: row.body
                                        textFormat: Text.PlainText
                                        color: owen.c.dim
                                        font.pixelSize: 13
                                        wrapMode: Text.Wrap
                                    }
                                    TapHandler { onTapped: parent.open = !parent.open }
                                }
                            }
                            Component {
                                id: plan
                                Item {
                                    implicitHeight: card.height
                                    Rectangle {
                                        id: card
                                        x: 12
                                        width: parent.width - 24
                                        height: inside.implicitHeight + 24
                                        radius: 10
                                        color: owen.c.card
                                        border.color: row.done ? owen.c.line : owen.c.accent
                                        ColumnLayout {
                                            id: inside
                                            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                                            spacing: 9
                                            Text { text: owen.tr("Plan propuesto"); color: owen.c.ink; font { pixelSize: 15; bold: true } }
                                            Text {
                                                visible: row.body
                                                text: row.body; color: owen.c.ink; font.pixelSize: 14
                                                textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true
                                            }
                                            Repeater {
                                                model: row.data_.steps || []
                                                RowLayout {
                                                    id: line
                                                    required property int index
                                                    required property var modelData
                                                    spacing: 9
                                                    Rectangle {
                                                        implicitWidth: 22; implicitHeight: 22; radius: 11
                                                        color: owen.c.soft
                                                        Layout.alignment: Qt.AlignTop
                                                        Text { anchors.centerIn: parent; text: line.index + 1
                                                               color: owen.c.accent; font { pixelSize: 12; bold: true } }
                                                    }
                                                    ColumnLayout {
                                                        spacing: 1
                                                        Text { text: line.modelData.title; color: owen.c.ink; font { pixelSize: 14; bold: true }
                                                               wrapMode: Text.Wrap; Layout.fillWidth: true }
                                                        Text { text: line.modelData.detail; visible: text; color: owen.c.dim; font.pixelSize: 12
                                                               textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true }
                                                    }
                                                }
                                            }
                                            Text {
                                                visible: row.done !== "" || !!row.data_.desk
                                                text: row.done === "yes" ? owen.tr("Plan aprobado") : row.done === "no" ? owen.tr("Plan cancelado") :
                                                      owen.tr("Este plan sólo se puede aceptar frente a QGIS.")
                                                color: owen.c.dim; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true
                                            }
                                            RowLayout {
                                                visible: row.done === ""
                                                spacing: 10
                                                Flat { text: owen.tr("Cancelar"); objectName: "planNo"; Layout.fillWidth: true; enabled: !owen.sending
                                                       onClicked: owen.act("plan", {id: row.eid, ok: false}) }
                                                Flat { text: owen.tr("Aceptar"); objectName: "planYes"; strong: true; Layout.fillWidth: true
                                                       visible: !row.data_.desk; enabled: !owen.sending
                                                       onClicked: owen.act("plan", {id: row.eid, ok: true}) }
                                            }
                                        }
                                    }
                                }
                            }
                            Component {
                                id: choices
                                ColumnLayout {
                                    spacing: 6
                                    Repeater {
                                        model: row.data_.options || []
                                        Flat {
                                            required property string modelData
                                            text: modelData
                                            enabled: !owen.busy && !owen.sending
                                            Layout.leftMargin: 12
                                            Layout.rightMargin: 12
                                            Layout.fillWidth: true
                                            onClicked: owen.say(modelData)
                                        }
                                    }
                                }
                            }
                            Component {
                                id: image
                                Item {
                                    implicitHeight: row.shot ? shown.height : ask.height
                                    Flat {
                                        id: ask
                                        x: 12
                                        visible: !row.shot
                                        text: owen.tr("Tocar para ver la imagen")
                                        onClicked: owen.call("image", {id: row.eid}, 45000, function (a, problem) {
                                            if (!problem && a.blob)
                                                entries.setProperty(row.index, "shot", "data:image/jpeg;base64," + a.blob)
                                        })
                                    }
                                    Image {
                                        id: shown
                                        x: 12
                                        width: parent.width - 24
                                        height: status === Image.Ready ? width * implicitHeight / implicitWidth : 40
                                        source: row.shot
                                        cache: false
                                    }
                                }
                            }
                        }
                        footer: Text {
                            width: chat.width
                            leftPadding: 14
                            topPadding: 10
                            visible: owen.busy && !!owen.status.think
                            height: visible ? implicitHeight : 0
                            text: "✦ " + (owen.status.think || "") + "…"
                            color: owen.c.accent
                            font.pixelSize: 14
                            wrapMode: Text.Wrap
                        }
                        ColumnLayout {
                            anchors.centerIn: parent
                            visible: entries.count === 0
                            width: parent.width - 40
                            spacing: 10
                            Text { text: owen.tr("Pídele lo mismo que en QGIS. Los cambios esperan tu «Aceptar».")
                                   color: owen.c.dim; font.pixelSize: 15; wrapMode: Text.Wrap
                                   horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                            Flat { text: owen.tr("¿Qué capas hay en el proyecto?"); Layout.fillWidth: true; onClicked: owen.say(text) }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: under.implicitHeight + 16
                        color: owen.c.side
                        ColumnLayout {
                            id: under
                            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
                            spacing: 6
                            RowLayout {
                                visible: !!owen.status.modal
                                Text { text: owen.tr("QGIS espera respuesta en una ventana: %1").arg(owen.status.modal || "")
                                       color: owen.c.ink; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }
                                Flat { text: owen.tr("Cerrar esa ventana"); onClicked: owen.act("close") }
                            }
                            Text {
                                objectName: "owenNotice"
                                visible: owen.notice !== ""
                                text: owen.notice
                                color: owen.c.dim
                                font.pixelSize: 13
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                                TapHandler { onTapped: owen.notice = "" }
                            }
                            RowLayout {
                                spacing: 8
                                Flat {      // guarda un punto con lo escrito como nota
                                    text: "📍"
                                    objectName: "owenPoint"
                                    Accessible.name: owen.tr("Mi posición")
                                    enabled: !owen.sending
                                    onClicked: {
                                        const p = owen.place()
                                        if (p)
                                            owen.act("point", {lat: p.lat, lon: p.lon, acc: p.acc, note: input.text.trim().slice(0, 500)},
                                                     function (a, problem) { if (!problem) input.clear() })
                                    }
                                }
                                // Con TextEdit y no con TextArea: el estilo de QField encima el letrero y lo escrito.
                                Rectangle {
                                    objectName: "owenBox"
                                    Layout.fillWidth: true
                                    Layout.alignment: Qt.AlignBottom
                                    implicitHeight: Math.max(44, Math.min(120, input.implicitHeight + 22))
                                    color: owen.c.base
                                    radius: 12
                                    border.color: input.activeFocus ? owen.c.accent : owen.c.line
                                    Flickable {
                                        id: scroll
                                        anchors { fill: parent; margins: 11 }
                                        contentHeight: input.height
                                        clip: true
                                        interactive: contentHeight > height
                                        boundsBehavior: Flickable.StopAtBounds
                                        TextEdit {
                                            id: input
                                            objectName: "owenInput"
                                            width: scroll.width
                                            height: Math.max(implicitHeight, scroll.height)
                                            wrapMode: TextEdit.Wrap
                                            textFormat: TextEdit.PlainText
                                            verticalAlignment: TextEdit.AlignVCenter
                                            color: owen.c.ink
                                            selectionColor: owen.c.accent
                                            selectedTextColor: owen.c.onAccent
                                            selectByMouse: true
                                            font.pixelSize: 15
                                            Accessible.name: owen.tr("Escribe a Owen…")
                                            onCursorRectangleChanged: {
                                                const y = cursorRectangle.y, end = y + cursorRectangle.height
                                                if (y < scroll.contentY)
                                                    scroll.contentY = y
                                                else if (end > scroll.contentY + scroll.height)
                                                    scroll.contentY = end - scroll.height
                                            }
                                        }
                                    }
                                    Text {
                                        objectName: "owenHint"
                                        anchors { fill: parent; margins: 11 }
                                        visible: !input.length && !input.preeditText
                                        text: owen.tr("Escribe a Owen…")
                                        color: owen.c.dim
                                        font.pixelSize: 15
                                        verticalAlignment: Text.AlignVCenter
                                        elide: Text.ElideRight
                                    }
                                    MouseArea {         // sin teclado a la vista, tocar hace lugar antes de pedirlo
                                        anchors.fill: parent
                                        enabled: owen.touch && !owen.keysShown
                                        visible: enabled
                                        onClicked: panel.type()
                                    }
                                }
                                Flat {
                                    objectName: "owenSend"
                                    strong: true
                                    text: owen.busy && !owen.status.pending ? "■" : "↑"
                                    enabled: !owen.sending
                                    onClicked: {
                                        if (owen.busy && !owen.status.pending) {
                                            owen.act("stop")
                                        } else {
                                            Qt.inputMethod.commit()
                                            owen.say(input.text)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // ---- lienzo
                Item {
                    id: mapPage
                    property var extent: null       // rectángulo del mapa que se ve ahora
                    property bool follow: true
                    property int drawn: -1
                    property string title: ""
                    function load(more) {
                        if (canvas.loading || !owen.online || canvas.width < 50)
                            return
                        const px = Math.min(2, Screen.devicePixelRatio), side = Math.max(canvas.width, canvas.height) * px
                        const k = px * Math.min(1, 1100 / side)
                        canvas.loading = true
                        owen.call("map", Object.assign({w: Math.round(canvas.width * k), h: Math.round(canvas.height * k),
                                  view: follow ? null : extent}, more || {}), 45000, function (a, problem) {
                            canvas.loading = false
                            if (!problem && a.blob) {
                                canvas.source = "data:image/jpeg;base64," + a.blob
                                canvas.reset()
                                mapPage.extent = a.extent
                                mapPage.drawn = a.canvas
                                mapPage.title = a.scale || ""
                            } else {
                                canvas.reset()
                                owen.notice = a && a.text ? a.text : owen.tr("No llegó a QGIS. Intenta de nuevo.")
                            }
                        })
                    }
                    // El mapa de QGIS cambió: se vuelve a pedir si se está viendo.
                    readonly property int current: owen.status.canvas || 0
                    onCurrentChanged: if (tabs.currentIndex === 1 && panel.visible) refresh.restart()
                    Timer { id: refresh; interval: 400
                            onTriggered: if (mapPage.drawn !== mapPage.current) canvas.loading ? restart() : mapPage.load() }
                    Rectangle { anchors.fill: parent; color: "white" }
                    Viewer {
                        id: canvas
                        objectName: "owenCanvas"
                        anchors.fill: parent
                        live: true
                        onWidthChanged: if (mapPage.visible && !mapPage.extent) Qt.callLater(mapPage.load)
                        onSettled: (x, y, w, h) => {
                            const e = mapPage.extent
                            if (!e)
                                return
                            const dx = e[2] - e[0], dy = e[3] - e[1]
                            mapPage.follow = false
                            mapPage.extent = [e[0] + x * dx, e[3] - (y + h) * dy, e[0] + (x + w) * dx, e[3] - y * dy]
                            mapPage.load()
                        }
                    }
                    Rectangle {
                        visible: mapPage.title || owen.notice
                        anchors { left: parent.left; top: parent.top; margins: 10 }
                        width: Math.min(parent.width - 20, info.implicitWidth + 16)
                        height: info.height + 10
                        radius: 8
                        color: owen.c.side
                        opacity: 0.92
                        Text { id: info; x: 8; y: 5; width: Math.min(implicitWidth, mapPage.width - 36)
                               text: owen.notice || mapPage.title; color: owen.c.ink; font.pixelSize: 13; wrapMode: Text.Wrap }
                    }
                    ColumnLayout {
                        anchors { right: parent.right; bottom: parent.bottom; margins: 12 }
                        spacing: 8
                        Flat { text: "+"; Layout.fillWidth: true; onClicked: canvas.zoom(2) }
                        Flat { text: "−"; Layout.fillWidth: true; onClicked: canvas.zoom(0.5) }
                        Flat { text: owen.tr("Mi posición"); Layout.fillWidth: true; onClicked: {
                            const p = owen.place()
                            if (p) {
                                mapPage.follow = false
                                mapPage.load({at: [p.lat, p.lon]})
                            } } }
                        Flat { text: owen.tr("Seguir a QGIS"); Layout.fillWidth: true; checkable: false; checked: mapPage.follow
                               onClicked: { mapPage.follow = true; mapPage.load() } }
                    }
                }

                // ---- layouts
                ColumnLayout {
                    id: layoutPage
                    property string name: ""
                    property int page: 0
                    property int pages: 1
                    spacing: 0
                    function load() {
                        const names = owen.status.layouts || []
                        if (names.indexOf(name) < 0)
                            show(names.length ? names[0] : "", 0)
                        else
                            show(name, page)
                    }
                    function show(which, number) {
                        name = which
                        page = number
                        if (!which) {
                            sheet.source = ""
                            return
                        }
                        sheet.loading = true
                        owen.call("layout", {name: which, page: number}, 60000, function (a, problem) {
                            sheet.loading = false
                            if (which !== layoutPage.name || number !== layoutPage.page)
                                return
                            if (!problem && a.blob) {
                                sheet.source = "data:image/jpeg;base64," + a.blob
                                sheet.reset()
                                layoutPage.pages = a.pages
                            } else {
                                sheet.source = ""
                                owen.notice = a && a.text ? a.text : owen.tr("No llegó a QGIS. Intenta de nuevo.")
                            }
                        })
                    }
                    ListView {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 60
                        Layout.topMargin: 2
                        orientation: ListView.Horizontal
                        spacing: 8
                        leftMargin: 10
                        rightMargin: 10
                        model: owen.status.layouts || []
                        delegate: Flat {
                            required property string modelData
                            y: 8
                            width: Math.min(implicitWidth, 260)
                            text: modelData
                            checked: modelData === layoutPage.name
                            onClicked: layoutPage.show(modelData, 0)
                        }
                    }
                    Viewer {
                        id: sheet
                        objectName: "owenSheet"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Text {
                            anchors.centerIn: parent
                            visible: !layoutPage.name || (owen.notice !== "" && sheet.source == "")
                            text: layoutPage.name ? owen.notice : owen.tr("El proyecto no tiene layouts.")
                            width: parent.width - 40
                            wrapMode: Text.Wrap
                            horizontalAlignment: Text.AlignHCenter
                            color: owen.c.dim
                            font.pixelSize: 15
                        }
                    }
                    RowLayout {
                        visible: layoutPage.pages > 1
                        Layout.margins: 8
                        Flat { text: "‹"; enabled: layoutPage.page > 0; onClicked: layoutPage.show(layoutPage.name, layoutPage.page - 1) }
                        Text { text: owen.tr("Página %1 de %2").arg(layoutPage.page + 1).arg(layoutPage.pages); color: owen.c.ink
                               horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                        Flat { text: "›"; enabled: layoutPage.page + 1 < layoutPage.pages
                               onClicked: layoutPage.show(layoutPage.name, layoutPage.page + 1) }
                    }
                }
            }
            Item { Layout.fillWidth: true
                   Layout.preferredHeight: Math.max(panel.keyboard, owen.bottomGap) }
        }
    }
}
