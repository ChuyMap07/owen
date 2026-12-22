// Complemento de proyecto para QField con Qt 6. Sólo prepara un borrador en Telegram.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: plugin
    property string startPoint: ""
    property string error: ""
    readonly property color accent: "#006854"

    function link(bot, message) {
        const user = bot.trim().replace(/^@/, "")
        const draft = message.trim()
        if (!/^[A-Za-z][A-Za-z0-9_]{1,28}bot$/i.test(user) ||
                !draft.length || draft.length > 800 ||
                /[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]/.test(draft) ||
                /\b[0-9]{5,}:[a-zA-Z0-9_-]{20,}/.test(draft) ||
                /^\/(?:aprobar|vincular)\b/i.test(draft))
            return ""
        try {
            return "tg://resolve?domain=" + user + "&text=" + encodeURIComponent(draft)
        } catch (e) {
            return ""
        }
    }

    function coordinates(info) {
        if (!info || !info.latitudeValid || !info.longitudeValid ||
                typeof info.latitude !== "number" || typeof info.longitude !== "number" ||
                !(Math.abs(info.latitude) <= 90 && Math.abs(info.longitude) <= 180))
            return ""
        return info.latitude.toFixed(7) + " " + info.longitude.toFixed(7)
    }

    function usePosition(measure) {
        error = ""
        let point = ""
        try {
            const source = iface.positioning()
            if (source && source.active)
                point = coordinates(source.positionInformation)
        } catch (e) {
            point = ""
        }
        if (!point) {
            error = qsTr("Activa el posicionamiento en QField y espera una ubicación válida.")
            return
        }
        if (measure === "save") {
            message.text = "/punto " + point + " "
        } else if (!measure) {
            message.text = "/utm " + point
        } else if (startPoint.length === 0) {
            startPoint = point
        } else {
            message.text = "/distancia " + startPoint + " " + point
            startPoint = ""
        }
    }

    Component.onCompleted: iface.addItemToPluginsToolbar(openButton)

    Button {
        id: openButton
        objectName: "owenButton"
        text: "Owen"
        implicitWidth: 60
        implicitHeight: 48
        Accessible.name: qsTr("Preparar una petición para Owen")
        background: Rectangle {
            color: openButton.down ? "#004639" : plugin.accent
            radius: 12
        }
        contentItem: Text {
            text: openButton.text
            color: "white"
            font.bold: true
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        onClicked: panel.open()
    }

    Popup {
        id: panel
        objectName: "owenPanel"
        parent: iface.mainWindow().contentItem
        width: Math.min(parent.width - 20, 440)
        height: Math.min(parent.height - 24, body.implicitHeight + 32)
        anchors.centerIn: parent
        padding: 16
        modal: true
        closePolicy: Popup.CloseOnEscape
        background: Rectangle { color: "#f8fbfa"; radius: 14 }
        onClosed: {
            plugin.startPoint = ""
            plugin.error = ""
            message.clear()
        }

        contentItem: ScrollView {
            id: scroll
            objectName: "owenScroll"
            clip: true
            contentWidth: availableWidth
            contentHeight: body.implicitHeight
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ColumnLayout {
                id: body
                width: scroll.availableWidth
                spacing: 9
                Label {
                    text: qsTr("Owen en QGIS")
                    font.pixelSize: 23
                    font.bold: true
                    color: "#173635"
                }
                Label {
                    text: qsTr("Nombre público del bot vinculado en QGIS")
                    color: "#254d48"
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
                TextField {
                    id: bot
                    objectName: "owenBot"
                    Layout.fillWidth: true
                    Layout.minimumHeight: 44
                    maximumLength: 33
                    placeholderText: "@MiOwenBot"
                    color: "#193633"
                    placeholderTextColor: "#617675"
                    background: Rectangle {
                        color: "white"
                        radius: 7
                        border.color: bot.activeFocus ? plugin.accent : "#a9bbb8"
                    }
                    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                    onTextChanged: plugin.error = ""
                    validator: RegularExpressionValidator { regularExpression: /@?[a-zA-Z0-9_]{0,32}/ }
                }
                GridLayout {
                    columns: width < 330 ? 2 : 4
                    Layout.fillWidth: true
                    Button {
                        text: qsTr("Capas")
                        Layout.fillWidth: true
                        Layout.minimumHeight: 44
                        onClicked: message.text = qsTr("Lista las capas")
                    }
                    Button {
                        text: qsTr("Mapa")
                        Layout.fillWidth: true
                        Layout.minimumWidth: 48
                        Layout.minimumHeight: 44
                        onClicked: message.text = "/mapa"
                    }
                    Button {
                        text: qsTr("Mi UTM")
                        Layout.fillWidth: true
                        Layout.minimumHeight: 44
                        onClicked: plugin.usePosition(false)
                    }
                    Button {
                        text: qsTr("Guardar punto")
                        Layout.fillWidth: true
                        Layout.columnSpan: 2
                        Layout.minimumHeight: 44
                        onClicked: plugin.usePosition("save")
                    }
                    Button {
                        text: plugin.startPoint ? qsTr("Punto B") : qsTr("Punto A")
                        Layout.fillWidth: true
                        Layout.minimumHeight: 44
                        onClicked: plugin.usePosition(true)
                    }
                }
                Label {
                    text: plugin.startPoint.length > 0 ?
                          qsTr("A · %1. Muévete y toca Punto B para medir.").arg(plugin.startPoint) :
                          qsTr("Usa Punto A y luego Punto B para medir una distancia.")
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: plugin.accent
                }
                TextArea {
                    id: message
                    objectName: "owenMessage"
                    Layout.fillWidth: true
                    Layout.minimumHeight: 92
                    wrapMode: TextEdit.Wrap
                    color: "#193633"
                    placeholderTextColor: "#617675"
                    padding: 10
                    background: Rectangle {
                        color: "white"
                        radius: 7
                        border.color: message.activeFocus ? plugin.accent : "#a9bbb8"
                    }
                    placeholderText: qsTr("Escribe una petición para el proyecto abierto en QGIS")
                    onTextChanged: plugin.error = ""
                }
                Label {
                    text: qsTr("Revisa el destinatario y pulsa Enviar en Telegram. Evita claves y coordenadas sensibles.")
                    color: "#254d48"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }
                Label {
                    visible: plugin.error.length > 0
                    text: plugin.error
                    color: "#9c321d"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }
                Button {
                    id: draftButton
                    objectName: "owenDraft"
                    text: qsTr("Abrir borrador en Telegram")
                    Layout.fillWidth: true
                    Layout.minimumHeight: 48
                    background: Rectangle {
                        color: draftButton.down ? "#004639" : plugin.accent
                        radius: 9
                    }
                    contentItem: Text {
                        text: draftButton.text
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        font.bold: true
                        color: "white"
                    }
                    onClicked: {
                        const url = plugin.link(bot.text, message.text)
                        if (!url) {
                            plugin.error = qsTr("Revisa el nombre del bot y escribe una sola línea de hasta 800 caracteres. Vincula y aprueba en Telegram.")
                            return
                        }
                        Qt.inputMethod.hide()
                        if (!Qt.openUrlExternally(url))
                            plugin.error = qsTr("No se abrió Telegram. Copia el texto y pégalo en el chat privado.")
                    }
                }
                Button {
                    text: qsTr("Cerrar y borrar borrador")
                    Layout.fillWidth: true
                    Layout.minimumHeight: 44
                    onClicked: panel.close()
                }
            }
        }
    }
}
