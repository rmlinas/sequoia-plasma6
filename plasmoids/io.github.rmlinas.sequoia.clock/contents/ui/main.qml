// SPDX-FileCopyrightText: 2026 rmlinas
// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore

PlasmoidItem {
    id: root
    property date currentDate: new Date()
    readonly property bool vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical

    preferredRepresentation: compactRepresentation

    Timer {
        interval: 1000
        repeat: true
        running: true
        onTriggered: root.currentDate = new Date()
    }

    Plasmoid.onActivated: root.expanded = !root.expanded

    compactRepresentation: RowLayout {
        id: compactRow
        Layout.preferredWidth: root.vertical ? 36 : 154
        Layout.preferredHeight: 36
        spacing: 6

        Kirigami.Icon {
            Layout.preferredWidth: 20
            Layout.preferredHeight: 20
            source: "clock"
            visible: root.vertical
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            visible: !root.vertical

            QQC2.Label {
                Layout.fillWidth: true
                text: Qt.formatTime(root.currentDate, "h:mm AP")
                color: Kirigami.Theme.textColor
                font.pixelSize: 13
                font.bold: true
                horizontalAlignment: Text.AlignRight
            }

            QQC2.Label {
                Layout.fillWidth: true
                text: Qt.formatDate(root.currentDate, "ddd d MMM")
                color: Kirigami.Theme.disabledTextColor
                font.pixelSize: 11
                horizontalAlignment: Text.AlignRight
            }
        }

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.expanded = !root.expanded
        }
    }

    fullRepresentation: ColumnLayout {
        Layout.preferredWidth: 280
        Layout.preferredHeight: 300
        Layout.minimumWidth: 240
        Layout.minimumHeight: 240
        spacing: 8

        QQC2.Label {
            Layout.fillWidth: true
            text: Qt.formatTime(root.currentDate, "h:mm AP")
            color: Kirigami.Theme.textColor
            font.pixelSize: 28
            font.bold: true
            horizontalAlignment: Text.AlignHCenter
        }

        QQC2.Label {
            Layout.fillWidth: true
            text: Qt.formatDate(root.currentDate, "dddd, d MMMM yyyy")
            color: Kirigami.Theme.disabledTextColor
            font.pixelSize: 14
            horizontalAlignment: Text.AlignHCenter
        }

        QQC2.Calendar {
            Layout.fillWidth: true
            Layout.fillHeight: true
        }
    }
}
